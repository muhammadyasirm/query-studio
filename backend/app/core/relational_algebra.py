"""AST -> relational algebra: operator tree + formal Unicode expression.

Mapping: FROM -> relations (ρ for aliases), JOIN -> ⋈ (⟕ ⟖ ⟗ outer, × cross),
WHERE -> σ, GROUP BY/aggregates -> γ, HAVING -> σ over γ, SELECT list -> π,
DISTINCT -> δ, ORDER BY -> τ, LIMIT/OFFSET -> λ, UNION/INTERSECT/EXCEPT -> ∪ ∩ −.
CTEs are inlined (wrapped in ρ); subqueries in conditions are attached as extra
child plans of the σ/π node and listed as Q1, Q2... in the formal expression.
"""
from typing import Optional

from sqlglot import exp

from app.core.config import MAX_RA_DEPTH, STAGE_RA
from app.core.errors import PipelineError
from app.core.parser import ParsedQuery
from app.core.sqlutil import QUERY_TYPES, SET_OPERATIONS, child_expressions, get_arg
from app.models.schemas import RaNode, RaResult

_SET_SYMBOLS = {"Union": ("union", "∪"), "Intersect": ("intersection", "∩"),
                "Except": ("difference", "−")}
_OUTER = {"LEFT": "⟕", "RIGHT": "⟖", "FULL": "⟗"}


class RaBuilder:
    def __init__(self, dialect: str) -> None:
        self.dialect = dialect
        self.counter = 0

    def _sql(self, node: exp.Expression) -> str:
        return node.sql(dialect=self.dialect)

    def _node(self, operator: str, symbol: str, args: list[str],
              children: Optional[list[RaNode]] = None) -> RaNode:
        self.counter += 1
        return RaNode(id=f"ra{self.counter}", operator=operator, symbol=symbol,
                      args=args, children=children or [])

    # ---------- queries ----------
    def convert(self, q: exp.Expression, env: dict[str, exp.Expression], depth: int = 0) -> RaNode:
        if depth > MAX_RA_DEPTH:
            raise PipelineError(STAGE_RA, "Query is nested too deeply for relational algebra.")
        if isinstance(q, exp.Subquery):
            return self.convert(q.this, env, depth + 1)
        if isinstance(q, SET_OPERATIONS):
            operator, symbol = _SET_SYMBOLS.get(type(q).__name__, ("union", "∪"))
            args = [] if q.args.get("distinct") else ["ALL"]
            node = self._node(operator, symbol, args, [
                self.convert(q.this, env, depth + 1), self.convert(q.expression, env, depth + 1)])
            return self._tail(node, q)
        if isinstance(q, exp.Select):
            return self._select(q, env, depth)
        raise PipelineError(STAGE_RA, f"Cannot convert {type(q).__name__} to relational algebra.")

    def _select(self, q: exp.Select, env: dict[str, exp.Expression], depth: int) -> RaNode:
        env = dict(env)
        with_ = get_arg(q, "with", "with_")
        if with_ is not None:
            for cte in with_.expressions:
                env[cte.alias.lower()] = cte.this
        from_ = get_arg(q, "from", "from_")
        current = self._relation(from_.this, env, depth) if from_ is not None else \
            self._node("relation", "R", ["(no FROM clause)"])
        for join in q.args.get("joins") or []:
            current = self._join(current, join, env, depth)

        where = q.args.get("where")
        if where is not None:
            current = self._with_subplans(
                self._node("selection", "σ", [self._sql(where.this)], [current]),
                [where.this], env, depth)

        projections = list(q.args.get("expressions") or [])
        having = q.args.get("having")
        group = q.args.get("group")
        order = q.args.get("order")
        agg_nodes: list[exp.Expression] = []
        for source in projections + ([having.this] if having is not None else []) + \
                ([o for o in order.expressions] if order is not None else []):
            self._collect_aggs(source, agg_nodes)
        agg_alias = {self._sql(p.this): p.alias for p in projections
                     if isinstance(p, exp.Alias) and isinstance(p.this, exp.AggFunc)}
        if group is not None or agg_nodes:
            args = []
            if group is not None and group.expressions:
                args.append("group by: " + ", ".join(self._sql(g) for g in group.expressions))
            seen: set[str] = set()
            for agg in agg_nodes:
                text = self._sql(agg)
                if text in seen:
                    continue
                seen.add(text)
                args.append(f"{text} AS {agg_alias[text]}" if text in agg_alias else text)
            current = self._node("aggregation", "γ", args, [current])
            if having is not None:
                current = self._with_subplans(
                    self._node("selection", "σ", [self._sql(having.this)], [current]),
                    [having.this], env, depth)

        proj_args = []
        for p in projections:
            if isinstance(p, exp.Alias) and isinstance(p.this, exp.AggFunc):
                proj_args.append(p.alias)  # the γ operator already computed it under this name
            else:
                proj_args.append(self._sql(p))
        current = self._with_subplans(
            self._node("projection", "π", proj_args or ["*"], [current]), projections, env, depth)
        if q.args.get("distinct"):
            current = self._node("distinct", "δ", [], [current])
        return self._tail(current, q)

    def _tail(self, node: RaNode, q: exp.Expression) -> RaNode:
        order = q.args.get("order")
        if order is not None:
            node = self._node("sort", "τ", [self._sql(o) for o in order.expressions], [node])
        limit, offset = q.args.get("limit"), q.args.get("offset")
        args = []
        if limit is not None and limit.args.get("expression") is not None:
            args.append(f"LIMIT {self._sql(limit.args['expression'])}")
        if offset is not None and offset.args.get("expression") is not None:
            args.append(f"OFFSET {self._sql(offset.args['expression'])}")
        if args:
            node = self._node("limit", "λ", args, [node])
        return node

    # ---------- sources ----------
    def _relation(self, src: exp.Expression, env: dict[str, exp.Expression], depth: int) -> RaNode:
        if isinstance(src, exp.Table):
            name, alias = src.name, src.alias_or_name
            if name.lower() in env:
                inner_env = {k: v for k, v in env.items() if k != name.lower()}
                inner = self.convert(env[name.lower()], inner_env, depth + 1)
                return self._node("rename", "ρ", [alias], [inner])
            rel = self._node("relation", "R", [name or self._sql(src)])
            if alias and alias != name:
                return self._node("rename", "ρ", [alias], [rel])
            return rel
        if isinstance(src, exp.Subquery):
            inner = self.convert(src.this, env, depth + 1)
            return self._node("rename", "ρ", [src.alias], [inner]) if src.alias else inner
        return self._node("relation", "R", [self._sql(src)])

    def _join(self, left: RaNode, join: exp.Join, env: dict[str, exp.Expression],
              depth: int) -> RaNode:
        right = self._relation(join.this, env, depth)
        side, kind, method = join.side, join.kind, join.method
        on, using = join.args.get("on"), join.args.get("using")
        args: list[str] = []
        if on is not None:
            args.append(self._sql(on))
        elif using:
            args.append("USING (" + ", ".join(u.name for u in using) + ")")
        elif method == "NATURAL":
            args.append("NATURAL")
        if side in _OUTER:
            return self._node("join", _OUTER[side], args, [left, right])
        if kind == "CROSS" or (not args and not method):
            return self._node("cross_join", "×", [], [left, right])
        return self._node("join", "⋈", args, [left, right])

    # ---------- helpers ----------
    def _collect_aggs(self, node: exp.Expression, out: list[exp.Expression]) -> None:
        if isinstance(node, (exp.Window, exp.Subquery) + QUERY_TYPES):
            return
        if isinstance(node, exp.AggFunc):
            out.append(node)
            return
        for child in child_expressions(node):
            self._collect_aggs(child, out)

    def _subqueries(self, node: exp.Expression, out: list[exp.Expression]) -> None:
        if isinstance(node, (exp.Subquery,) + QUERY_TYPES):
            out.append(node)
            return
        for child in child_expressions(node):
            self._subqueries(child, out)

    def _with_subplans(self, node: RaNode, exprs: list[exp.Expression],
                       env: dict[str, exp.Expression], depth: int) -> RaNode:
        subs: list[exp.Expression] = []
        for e in exprs:
            self._subqueries(e, subs)
        for sub in subs:
            node.children.append(self.convert(sub, env, depth + 1))
        return node


def to_expression(node: RaNode) -> str:
    """Formal Unicode expression for an RA tree."""
    op, args = node.operator, ", ".join(node.args)
    sub = f"_{{{args}}}" if args else ""
    if op == "relation":
        return node.args[0]
    kids = [to_expression(c) for c in node.children]
    if op in ("join", "cross_join", "union", "intersection", "difference"):
        return f"({kids[0]} {node.symbol}{sub} {kids[1]})"
    extras = ""
    if op in ("selection", "projection") and len(kids) > 1:
        extras = " [" + "; ".join(f"Q{i} = {k}" for i, k in enumerate(kids[1:], start=1)) + "]"
    return f"{node.symbol}{sub}({kids[0]}){extras}"


def build_relational_algebra(parsed: ParsedQuery, dialect: str) -> RaResult:
    """Convert a parsed query into an RA tree and formal expression."""
    builder = RaBuilder(dialect)
    try:
        tree = builder.convert(parsed.expression, {})
        return RaResult(tree=tree, expression=to_expression(tree))
    except RecursionError as exc:
        raise PipelineError(STAGE_RA, "Query is nested too deeply for relational algebra.") from exc
