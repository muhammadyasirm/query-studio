"""Semantic analysis: validates the parsed query against a catalog.

Checks: tables/columns exist, aliases resolve, unqualified columns are not
ambiguous, comparison/arithmetic type compatibility, GROUP BY coverage,
aggregate placement, function arity, set-operation shape, subquery shape.
Every check links to an AST node id so the UI can highlight it.
"""
import re
from dataclasses import dataclass, field
from typing import Optional

from sqlglot import exp

from app.core.catalog import (CAT_BOOL, CAT_DATE, CAT_NUMERIC, CAT_STRING, Catalog,
                              ColumnInfo, categorize)
from app.core.parser import ParsedQuery
from app.core.sqlutil import QUERY_TYPES, SET_OPERATIONS, child_expressions, get_arg
from app.models.schemas import ResolvedColumn, SemanticCheck, SemanticResult

DATE_UNITS = frozenset({"DAY", "MONTH", "YEAR", "HOUR", "MINUTE", "SECOND", "WEEK",
                        "QUARTER", "MICROSECOND", "DOW", "EPOCH"})
FUNCTION_ARITY: dict[str, tuple[int, Optional[int]]] = {
    "COUNT": (1, 1), "SUM": (1, 1), "AVG": (1, 1), "MIN": (1, 1), "MAX": (1, 1),
    "UPPER": (1, 1), "LOWER": (1, 1), "LENGTH": (1, 1), "ABS": (1, 1),
    "CEIL": (1, 2), "FLOOR": (1, 2), "ROUND": (1, 2), "POWER": (2, 2),
    "COALESCE": (1, None), "CONCAT": (1, None), "NULLIF": (2, 2), "IFNULL": (2, 2),
    "SUBSTRING": (2, 3), "REPLACE": (3, 3),
}
COMPARISONS = (exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE)
ARITHMETIC = (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod)
_IGNORED_FUNC_ARGS = frozenset({"distinct", "big_int", "safe", "ignore_nulls",
                                "respect_nulls", "kind", "is_numeric", "default"})
_SKIP_TYPES = (exp.Window, exp.Subquery) + QUERY_TYPES


@dataclass
class Source:
    """A name visible in FROM: table, CTE, derived table."""
    alias: str
    name: str
    columns: dict[str, ColumnInfo]
    kind: str
    pk: frozenset = frozenset()
    open: bool = False  # unknown shape (missing table etc.): accept any column


@dataclass
class Scope:
    parent: Optional["Scope"] = None
    sources: dict[str, Source] = field(default_factory=dict)
    ctes: dict[str, Source] = field(default_factory=dict)
    alias_exprs: dict[str, exp.Expression] = field(default_factory=dict)


def _looks_numeric(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False


class SemanticAnalyzer:
    def __init__(self, catalog: Catalog, node_ids: dict[int, str], dialect: str) -> None:
        self.catalog = catalog
        self.node_ids = node_ids
        self.dialect = dialect
        self.checks: list[SemanticCheck] = []
        self.resolved: list[ResolvedColumn] = []
        self.col_info: dict[int, ColumnInfo] = {}
        self.col_source: dict[int, tuple[str, str]] = {}
        self.sub_cols: dict[int, list[ColumnInfo]] = {}

    # ---------- infrastructure ----------
    def add(self, status: str, message: str, node: Optional[exp.Expression] = None) -> None:
        node_id = self.node_ids.get(id(node)) if node is not None else None
        self.checks.append(SemanticCheck(status=status, message=message, node_id=node_id))  # type: ignore[arg-type]

    def run(self, root: exp.Expression) -> SemanticResult:
        self._query(root, None)
        errors = [c for c in self.checks if c.status == "fail"]
        warnings = [c for c in self.checks if c.status == "warn"]
        return SemanticResult(valid=not errors, checks=self.checks, errors=errors,
                              warnings=warnings, resolved_columns=self.resolved)

    # ---------- queries ----------
    def _query(self, q: exp.Expression, parent: Optional[Scope]) -> list[ColumnInfo]:
        if isinstance(q, exp.Subquery):
            return self._query(q.this, parent)
        if isinstance(q, SET_OPERATIONS):
            left = self._query(q.this, parent)
            right = self._query(q.expression, parent)
            op = type(q).__name__.upper()
            if len(left) != len(right):
                self.add("fail", f"{op} branches return different column counts "
                                 f"({len(left)} vs {len(right)})", q)
            else:
                self.add("pass", f"{op} branches both return {len(left)} column(s)", q)
                for i, (a, b) in enumerate(zip(left, right), start=1):
                    if CAT_STRING in (a.category, b.category) and a.category != b.category \
                            and "unknown" not in (a.category, b.category):
                        self.add("warn", f"{op} column {i} mixes {a.category} and {b.category}", q)
            return left
        if isinstance(q, exp.Select):
            return self._select(q, parent)
        return []

    def _select(self, q: exp.Select, parent: Optional[Scope]) -> list[ColumnInfo]:
        scope = Scope(parent=parent)
        with_ = get_arg(q, "with", "with_")
        if with_ is not None:
            for cte in with_.expressions:
                self._cte(cte, scope, bool(with_.args.get("recursive")))
        from_ = get_arg(q, "from", "from_")
        if from_ is not None:
            self._source(from_.this, scope)
        joins = q.args.get("joins") or []
        for join in joins:
            self._source(join.this, scope)

        projections = list(q.args.get("expressions") or [])
        for p in projections:
            if isinstance(p, exp.Alias):
                scope.alias_exprs[p.alias.lower()] = p.this
        for p in projections:
            self._expr(p, scope, False)
        for join in joins:
            self._join_condition(join, scope)

        where = q.args.get("where")
        if where is not None:
            for agg in self._aggs(where.this):
                self.add("fail", f"Aggregate '{agg.sql()}' is not allowed in WHERE; use HAVING", agg)
            self._expr(where.this, scope, False)
        group = q.args.get("group")
        if group is not None:
            for g in group.expressions:
                self._expr(g, scope, True)
        having = q.args.get("having")
        if having is not None:
            self._expr(having.this, scope, True)
        order = q.args.get("order")
        if order is not None:
            for o in order.expressions:
                self._expr(o, scope, True)

        has_agg = any(self._aggs(p) for p in projections) or \
            (having is not None and bool(self._aggs(having.this)))
        if group is not None or has_agg:
            self._check_grouping(scope, projections, group, having, order)
        self._check_limit(q)
        return self._output_columns(projections, scope)

    def _cte(self, cte: exp.Expression, scope: Scope, recursive: bool) -> None:
        name = cte.alias
        if recursive:
            scope.ctes[name.lower()] = Source(name, name, {}, "cte", open=True)
        cols = self._query(cte.this, scope)
        table_alias = cte.args.get("alias")
        renames = [c.name for c in table_alias.columns] if table_alias is not None else []
        if renames and len(renames) == len(cols):
            cols = [ColumnInfo(n, c.data_type, c.category) for n, c in zip(renames, cols)]
        scope.ctes[name.lower()] = Source(name, name, {c.name.lower(): c for c in cols}, "cte")
        self.add("pass", f"CTE '{name}' defined with {len(cols)} column(s)", cte)

    def _find_cte(self, scope: Optional[Scope], name: str) -> Optional[Source]:
        while scope is not None:
            if name.lower() in scope.ctes:
                return scope.ctes[name.lower()]
            scope = scope.parent
        return None

    def _find_source(self, scope: Optional[Scope], alias: str) -> Optional[Source]:
        while scope is not None:
            if alias.lower() in scope.sources:
                return scope.sources[alias.lower()]
            scope = scope.parent
        return None

    def _register(self, scope: Scope, source: Source, node: exp.Expression) -> None:
        key = source.alias.lower()
        if key in scope.sources:
            self.add("fail", f"Duplicate table alias '{source.alias}'; each table in FROM "
                             f"needs a unique name or alias", node)
        scope.sources[key] = source

    def _source(self, node: exp.Expression, scope: Scope) -> None:
        if isinstance(node, exp.Table):
            name = node.name
            if not name:
                alias = node.alias_or_name or "table_function"
                self.add("warn", f"Table-valued expression '{node.sql()}' is not verified", node)
                self._register(scope, Source(alias, alias, {}, "function", open=True), node)
                return
            alias = node.alias_or_name
            cte = self._find_cte(scope, name)
            if cte is not None:
                source = Source(alias, cte.name, cte.columns, "cte", cte.pk, cte.open)
                self.add("pass", f"'{name}' resolves to a CTE in scope", node)
            else:
                table = self.catalog.get_table(name)
                if table is None:
                    self.add("fail", f"Table '{name}' does not exist in the catalog", node)
                    source = Source(alias, name, {}, "table", open=True)
                else:
                    self.add("pass", f"Table '{name}' exists in the catalog", node)
                    source = Source(alias, table.name, dict(table.columns), "table",
                                    frozenset(table.pk_columns))
            self._register(scope, source, node)
        elif isinstance(node, exp.Subquery):
            cols = self._query(node.this, scope.parent)
            alias = node.alias
            if alias:
                self.add("pass", f"Derived table '{alias}' exposes {len(cols)} column(s)", node)
            else:
                self.add("warn", "Derived table has no alias; MySQL requires an alias on every derived table", node)
            self._register(scope, Source(alias or "subquery", alias or "subquery",
                                         {c.name.lower(): c for c in cols}, "subquery"), node)
        else:
            self.add("warn", f"FROM item '{node.sql()}' is not verified", node)

    def _join_condition(self, join: exp.Join, scope: Scope) -> None:
        on = join.args.get("on")
        if on is not None:
            self._expr(on, scope, False)
        for ident in join.args.get("using") or []:
            name = ident.name.lower()
            if any(s.open for s in scope.sources.values()):
                continue
            holders = [s for s in scope.sources.values() if name in s.columns]
            if len(holders) >= 2:
                self.add("pass", f"USING column '{ident.name}' exists in both joined tables", join)
            else:
                self.add("fail", f"USING column '{ident.name}' must exist in both joined tables", join)

    def _output_columns(self, projections: list, scope: Scope) -> list[ColumnInfo]:
        out: list[ColumnInfo] = []
        for i, p in enumerate(projections, start=1):
            if isinstance(p, exp.Star):
                for s in scope.sources.values():
                    out.extend(s.columns.values())
            elif isinstance(p, exp.Column) and isinstance(p.this, exp.Star):
                s = self._find_source(scope, p.table)
                if s is not None:
                    out.extend(s.columns.values())
            else:
                target = p.this if isinstance(p, exp.Alias) else p
                name = p.alias_or_name or f"column_{i}"
                info = self.col_info.get(id(target))
                if info is not None:
                    out.append(ColumnInfo(name, info.data_type, info.category))
                else:
                    cat = self._cat(target) or "unknown"
                    out.append(ColumnInfo(name, cat.upper(), cat))
        return out

    def _check_limit(self, q: exp.Select) -> None:
        limit = q.args.get("limit")
        if limit is None:
            return
        value = limit.args.get("expression")
        if isinstance(value, exp.Literal) and value.is_string:
            self.add("fail", "LIMIT must be a number", limit)
        elif isinstance(value, exp.Neg):
            self.add("fail", "LIMIT must not be negative", limit)
        else:
            self.add("pass", "LIMIT value is valid", limit)

    # ---------- expressions ----------
    def _expr(self, node: exp.Expression, scope: Scope, aliases: bool) -> None:
        if isinstance(node, (exp.Subquery,) + QUERY_TYPES):
            self.sub_cols[id(node)] = self._query(node, scope)
            return
        if isinstance(node, exp.Column):
            self._column(node, scope, aliases)
            return
        if isinstance(node, exp.Alias):
            self._expr(node.this, scope, aliases)
            return
        for child in child_expressions(node):
            self._expr(child, scope, aliases)
        self._check_node(node)

    def _column(self, col: exp.Column, scope: Scope, aliases: bool) -> None:
        name, qualifier = col.name, col.table
        if isinstance(col.this, exp.Star):
            if qualifier and self._find_source(scope, qualifier) is None:
                self.add("fail", f"Unknown table or alias '{qualifier}' in '{qualifier}.*'", col)
            return
        lname = name.lower()
        if qualifier:
            src = self._find_source(scope, qualifier)
            if src is None:
                self.add("fail", f"Unknown table or alias '{qualifier}' used by column "
                                 f"'{qualifier}.{name}'", col)
                return
            self._bind(col, src, lname)
            return
        s: Optional[Scope] = scope
        while s is not None:
            matches = [x for x in s.sources.values() if lname in x.columns]
            if len(matches) > 1:
                self.add("fail", f"Column '{name}' is ambiguous: found in "
                                 f"{', '.join(m.alias for m in matches)}. Qualify it "
                                 f"(e.g. {matches[0].alias}.{name})", col)
                return
            if len(matches) == 1:
                self._bind(col, matches[0], lname)
                return
            if any(x.open for x in s.sources.values()):
                return  # a source is unknown; avoid cascading errors
            if aliases and s is scope and lname in s.alias_exprs:
                self.add("pass", f"'{name}' refers to a SELECT-list alias", col)
                return
            s = s.parent
        if name.upper() in DATE_UNITS:
            return
        self.add("fail", f"Column '{name}' does not exist in any table in scope", col)

    def _bind(self, col: exp.Column, src: Source, lname: str) -> None:
        info = src.columns.get(lname)
        if info is None:
            if not src.open:
                available = ", ".join(c.name for c in src.columns.values())
                self.add("fail", f"Column '{col.name}' does not exist in '{src.alias}' "
                                 f"(available: {available})", col)
            return
        self.col_info[id(col)] = info
        self.col_source[id(col)] = (src.alias.lower(), lname)
        self.resolved.append(ResolvedColumn(
            column=f"{src.alias}.{info.name}", table=src.name, data_type=info.data_type,
            node_id=self.node_ids.get(id(col))))
        self.add("pass", f"Column '{src.alias}.{info.name}' resolved ({info.data_type})", col)

    # ---------- type inference & node checks ----------
    def _cat(self, node: exp.Expression) -> Optional[str]:
        if isinstance(node, exp.Paren):
            return self._cat(node.this)
        if isinstance(node, exp.Column):
            info = self.col_info.get(id(node))
            return info.category if info else None
        if isinstance(node, exp.Literal):
            return CAT_STRING if node.is_string else CAT_NUMERIC
        if isinstance(node, exp.Boolean):
            return CAT_BOOL
        if isinstance(node, ARITHMETIC):
            cats = {self._cat(node.this), self._cat(node.expression)}
            return CAT_DATE if CAT_DATE in cats else CAT_NUMERIC
        if isinstance(node, (exp.DPipe, exp.Concat, exp.Upper, exp.Lower, exp.Substring, exp.Trim)):
            return CAT_STRING
        if isinstance(node, (exp.Count, exp.Sum, exp.Avg, exp.Length, exp.Abs, exp.Round)):
            return CAT_NUMERIC
        if isinstance(node, (exp.Min, exp.Max, exp.Coalesce)):
            return self._cat(node.this)
        if isinstance(node, exp.Cast):
            return categorize(node.to.sql()) if node.args.get("to") is not None else None
        if isinstance(node, (exp.CurrentDate, exp.CurrentTimestamp)):
            return CAT_DATE
        if isinstance(node, exp.Subquery):
            cols = self.sub_cols.get(id(node))
            return cols[0].category if cols and len(cols) == 1 else None
        return None

    def _check_node(self, node: exp.Expression) -> None:
        if isinstance(node, COMPARISONS):
            self._check_compare(node)
        elif isinstance(node, ARITHMETIC):
            self._check_arithmetic(node)
        elif isinstance(node, (exp.Sum, exp.Avg)):
            if self._cat(node.this) in (CAT_STRING, CAT_DATE):
                self.add("fail", f"{type(node).__name__.upper()} requires a numeric argument: "
                                 f"'{node.sql()}'", node)
        elif isinstance(node, (exp.Like, exp.ILike)):
            if self._cat(node.this) == CAT_NUMERIC:
                self.add("warn", f"LIKE applied to a numeric operand: '{node.sql()}'", node)
        elif isinstance(node, exp.In):
            query = node.args.get("query")
            cols = self.sub_cols.get(id(query)) if query is not None else None
            if cols is not None:
                if len(cols) != 1:
                    self.add("fail", f"IN subquery must return exactly one column (returns {len(cols)})", node)
                else:
                    self.add("pass", "IN subquery returns exactly one column", node)
        if isinstance(node, exp.Func):
            self._check_function(node)

    def _check_compare(self, node: exp.Binary) -> None:
        left, right = node.this, node.expression
        for side in (left, right):
            cols = self.sub_cols.get(id(side))
            if cols is not None and len(cols) != 1:
                self.add("fail", f"Scalar subquery in '{node.sql()}' must return one column", node)
                return
        lc, rc = self._cat(left), self._cat(right)
        if lc is None or rc is None or "unknown" in (lc, rc):
            return
        if lc == rc:
            self.add("pass", f"Comparison '{node.sql()}' has compatible types ({lc})", node)
            return
        for col_cat, lit in ((lc, right), (rc, left)):
            if isinstance(lit, exp.Literal) and lit.is_string:
                if col_cat == CAT_DATE:
                    self.add("pass", f"String literal in '{node.sql()}' is implicitly cast to a date", node)
                    return
                if col_cat == CAT_NUMERIC and _looks_numeric(lit.name):
                    self.add("warn", f"Numeric string compared with a number in '{node.sql()}' "
                                     f"(implicit conversion)", node)
                    return
        if {lc, rc} == {CAT_BOOL, CAT_NUMERIC} and self.dialect == "mysql":
            return
        status = "fail" if any(isinstance(x, exp.Literal) for x in (left, right)) else "warn"
        self.add(status, f"Type mismatch in '{node.sql()}': {lc} vs {rc}", node)

    def _check_arithmetic(self, node: exp.Binary) -> None:
        cats = (self._cat(node.this), self._cat(node.expression))
        if any(isinstance(x, exp.Interval) for x in (node.this, node.expression)):
            return
        if CAT_STRING in cats:
            lit = [x for x in (node.this, node.expression)
                   if isinstance(x, exp.Literal) and x.is_string and _looks_numeric(x.name)]
            if lit and self.dialect == "mysql":
                self.add("warn", f"Numeric string used in arithmetic '{node.sql()}'", node)
            else:
                self.add("fail", f"Arithmetic on a non-numeric operand in '{node.sql()}'", node)
        elif cats == (CAT_NUMERIC, CAT_NUMERIC):
            self.add("pass", f"Arithmetic operands in '{node.sql()}' are numeric", node)

    @staticmethod
    def _arg_count(node: exp.Func) -> int:
        count = 0
        for key, value in node.args.items():
            if key in _IGNORED_FUNC_ARGS or value is None or value is False:
                continue
            count += len(value) if isinstance(value, list) else 1
        return count

    def _check_function(self, node: exp.Func) -> None:
        if isinstance(node, exp.Anonymous):
            name, count = str(node.name).upper(), len(node.expressions)
        else:
            try:
                name = node.sql_name().upper()
            except Exception:
                return
            count = self._arg_count(node)
        arity = FUNCTION_ARITY.get(name)
        if arity is None:
            if isinstance(node, exp.Anonymous):
                self.add("warn", f"Function '{name}' is not in the analyzer's function list; "
                                 f"its arguments were not verified", node)
            return
        low, high = arity
        if count < low or (high is not None and count > high):
            expected = f"{low}" if low == high else f"{low}+" if high is None else f"{low}-{high}"
            self.add("fail", f"Function {name}() expects {expected} argument(s) but got {count}", node)
        else:
            self.add("pass", f"Function {name}() called with a valid number of arguments ({count})", node)

    # ---------- aggregates & grouping ----------
    def _aggs(self, node: exp.Expression) -> list[exp.Expression]:
        found: list[exp.Expression] = []

        def walk(n: exp.Expression) -> None:
            if isinstance(n, _SKIP_TYPES):
                return
            if isinstance(n, exp.AggFunc):
                found.append(n)
                return
            for c in child_expressions(n):
                walk(c)
        walk(node)
        return found

    def _bare_columns(self, node: exp.Expression, group_sql: set[str]) -> list[exp.Column]:
        out: list[exp.Column] = []

        def walk(n: exp.Expression) -> None:
            if isinstance(n, _SKIP_TYPES) or isinstance(n, exp.AggFunc):
                return
            if isinstance(n, exp.Column):
                out.append(n)
                return
            if group_sql and n.sql() in group_sql:
                return
            for c in child_expressions(n):
                walk(c)
        walk(node)
        return out

    def _check_grouping(self, scope: Scope, projections: list, group: Optional[exp.Expression],
                        having: Optional[exp.Expression], order: Optional[exp.Expression]) -> None:
        group_cols: set[tuple[str, str]] = set()
        group_sql: set[str] = set()
        for g in (group.expressions if group is not None else []):
            target = g
            if isinstance(g, exp.Literal) and not g.is_string and _looks_numeric(g.name):
                idx = int(float(g.name)) - 1
                if 0 <= idx < len(projections):
                    p = projections[idx]
                    target = p.this if isinstance(p, exp.Alias) else p
            elif isinstance(g, exp.Column) and not g.table and id(g) not in self.col_source \
                    and g.name.lower() in scope.alias_exprs:
                target = scope.alias_exprs[g.name.lower()]
            if isinstance(target, exp.Column) and id(target) in self.col_source:
                group_cols.add(self.col_source[id(target)])
            else:
                group_sql.add(target.sql())

        def covered(col: exp.Column) -> bool:
            src = self.col_source.get(id(col))
            if src is None or src in group_cols:
                return True
            source = self._find_source(scope, src[0])
            return bool(source and source.pk and all((src[0], pk) in group_cols for pk in source.pk))

        to_check: list[exp.Expression] = [p.this if isinstance(p, exp.Alias) else p for p in projections]
        if having is not None:
            to_check.append(having.this)
        if order is not None:
            to_check.extend(o.this if isinstance(o, exp.Ordered) else o for o in order.expressions)
        status = "warn"
        violations = 0
        for expr in to_check:
            if expr.sql() in group_sql:
                continue
            for col in self._bare_columns(expr, group_sql):
                if not covered(col):
                    violations += 1
                    self.add(status, f"Column '{col.sql()}' must appear in the GROUP BY clause "
                                     f"or be used in an aggregate function", col)
        if violations == 0:
            self.add("pass", "All non-aggregated columns are covered by GROUP BY / aggregates")


def analyze(parsed: ParsedQuery, catalog: Catalog, dialect: str) -> SemanticResult:
    """Run semantic analysis on a parsed query."""
    return SemanticAnalyzer(catalog, parsed.node_ids, dialect).run(parsed.expression)
