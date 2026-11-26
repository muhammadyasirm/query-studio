"""MySQL Query Optimizer integrated from SQL Query Doctor (AnshulTikariha/sql-query-doctor)."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import sqlglot
from sqlglot import exp, parse, parse_one
from sqlglot.errors import ParseError

from app.core.catalog import DEFAULT_SCHEMA
from app.core.config import MAX_QUERY_LENGTH, STAGE_OPTIMIZE
from app.core.errors import PipelineError
from app.models.schemas import OptimizationIssue, OptimizeResponse, QueryComplexity


class SQLAnalyzer:
    """
    SQL Query Analyzer and Optimizer (adapted from sql-query-doctor for MySQL).

    Provides rule-based analysis of MySQL queries including:
    - Syntax validation
    - Bad practice detection & optimization rewrites
    - Index recommendations
    - Query complexity metrics & pretty formatting
    """

    def __init__(self) -> None:
        self._table_columns = {
            t.name.lower(): [c.name for c in t.columns]
            for t in DEFAULT_SCHEMA.tables
        }
        self._table_columns.setdefault("users", ["id", "name", "email", "created_at"])
        self.optimization_rules = [
            self._rule_select_star,
            self._rule_missing_where,
            self._rule_in_clause_optimization,
            self._rule_order_by_limit,
            self._rule_unnecessary_distinct,
            self._rule_table_aliases,
            self._rule_leading_wildcard_like,
            self._rule_non_sargable_where,
            self._rule_index_hints,
        ]

    def analyze_query(self, query: str) -> OptimizeResponse:
        if not query or not query.strip():
            raise PipelineError(STAGE_OPTIMIZE, "The MySQL query is empty.",
                                hint="Enter a MySQL query to analyze and optimize.")
        if len(query) > MAX_QUERY_LENGTH:
            raise PipelineError(STAGE_OPTIMIZE, f"Query exceeds {MAX_QUERY_LENGTH} characters.")

        clean_query = query.strip()
        errors: List[str] = []
        warnings: List[str] = []
        suggestions: List[OptimizationIssue] = []
        index_recommendations: List[str] = []
        optimized_query = clean_query

        self._validate_syntax(clean_query, errors)

        if not errors:
            optimized_query = self._apply_optimization_rules(
                clean_query, warnings, suggestions, index_recommendations
            )

        formatted_query = self.format_query(optimized_query if not errors else clean_query)
        complexity = self.get_query_complexity(clean_query) if not errors else QueryComplexity()

        return OptimizeResponse(
            errors=errors,
            warnings=warnings,
            suggestions=suggestions,
            optimized_query=optimized_query,
            formatted_query=formatted_query,
            complexity=complexity,
            is_optimized=not errors and optimized_query.strip() != clean_query,
            index_recommendations=list(dict.fromkeys(index_recommendations)),
        )

    def _validate_syntax(self, query: str, errors: List[str]) -> None:
        try:
            parsed = parse(query, read="mysql")
            if not parsed or all(p is None for p in parsed):
                errors.append("Unable to parse MySQL query - check syntax")
                return
            # Guard against malformed SELECT FROM ... where sqlglot yields an empty projections list
            for stmt in parsed:
                if isinstance(stmt, exp.Select) and not (stmt.args.get("expressions") or []):
                    errors.append("SQL syntax error: SELECT statement has no columns before FROM")
        except ParseError as exc:
            errors.append(f"SQL syntax error: {str(exc).splitlines()[0]}")
        except Exception as exc:
            errors.append(f"Unexpected parsing error: {str(exc)}")

    def _apply_optimization_rules(
        self,
        query: str,
        warnings: List[str],
        suggestions: List[OptimizationIssue],
        index_recommendations: List[str],
    ) -> str:
        optimized_query = query
        for rule in self.optimization_rules:
            try:
                res = rule(optimized_query)
                if res:
                    warning, rewrite, issue, idx_hint = res
                    warnings.append(warning)
                    suggestions.append(issue)
                    if idx_hint:
                        index_recommendations.append(idx_hint)
                    if rewrite:
                        optimized_query = rewrite
            except Exception:
                continue
        return optimized_query

    def _rule_select_star(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        if not re.search(r"\bSELECT\s+\*", query, re.IGNORECASE):
            return None
        table_match = re.search(r"\bFROM\s+`?(\w+)`?", query, re.IGNORECASE)
        if not table_match:
            issue = OptimizationIssue(
                rule="avoid_select_star",
                severity="medium",
                title="Avoid SELECT *",
                description="SELECT * fetches all columns and prevents covering index optimizations in MySQL.",
                impact="Medium - reduces network I/O and memory usage",
            )
            return ("SELECT * is used - consider specifying only needed columns for better performance", None, issue, None)

        table_name = table_match.group(1)
        where_cols = re.findall(r"\bWHERE\s+`?(\w+)`?", query, re.IGNORECASE)
        order_cols = re.findall(r"\bORDER\s+BY\s+`?(\w+)`?", query, re.IGNORECASE)
        referenced = list(dict.fromkeys(where_cols + order_cols))

        catalog_cols = self._table_columns.get(table_name.lower())
        if catalog_cols:
            suggested = list(dict.fromkeys(referenced + catalog_cols[:4]))
        elif table_name.lower() == "users":
            suggested = list(dict.fromkeys(referenced + ["id", "name", "email", "created_at"]))
        elif table_name.lower() == "orders":
            suggested = list(dict.fromkeys(referenced + ["id", "user_id", "total", "status"]))
        elif table_name.lower() == "products":
            suggested = list(dict.fromkeys(referenced + ["id", "name", "price", "category"]))
        else:
            suggested = list(dict.fromkeys(referenced + ["id", "name"]))

        cols_str = ", ".join(suggested)
        optimized = re.sub(r"\bSELECT\s+\*", f"SELECT {cols_str}", query, count=1, flags=re.IGNORECASE)
        issue = OptimizationIssue(
            rule="avoid_select_star",
            severity="medium",
            title="Replace SELECT * with explicit columns",
            description=f"Selecting all columns from `{table_name}` increases disk/network I/O. Explicit columns ({cols_str}) enable covering indexes.",
            impact="High - smaller result payload & covering index potential",
        )
        return (
            f"SELECT * is used - consider specifying only needed columns for better performance. Suggested: {cols_str}",
            optimized,
            issue,
            None,
        )

    def _rule_missing_where(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        clean = re.sub(r"--[^\n]*|/\*[\s\S]*?\*/", " ", query)
        stmts = [s.strip() for s in clean.split(";") if s.strip()]
        risky: list[str] = []
        for stmt in stmts:
            m = re.match(r"^\s*(DELETE\s+FROM|UPDATE)\s+`?(\w+)`?", stmt, re.IGNORECASE)
            if m and not re.search(r"\bWHERE\b", stmt, re.IGNORECASE):
                risky.append(f"{m.group(1).upper()} `{m.group(2)}`")
        if risky:
            joined = ", ".join(risky)
            issue = OptimizationIssue(
                rule="missing_where_clause",
                severity="high",
                title="Missing WHERE clause in DELETE/UPDATE",
                description=f"Executing {joined} without a WHERE filter will modify or erase every row in the table.",
                impact="Critical - prevents accidental full-table data loss",
            )
            return (
                f"DELETE/UPDATE statement missing WHERE clause ({joined}) - this could affect all rows",
                None,
                issue,
                None,
            )
        return None

    def _rule_in_clause_optimization(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        in_match = re.search(r"\bIN\s*\(([^)]+)\)", query, re.IGNORECASE)
        if not in_match:
            return None
        values = [v.strip() for v in in_match.group(1).split(",") if v.strip()]
        if len(values) <= 10:
            return None

        try:
            nums = [int(v) for v in values if v.isdigit()]
            if len(nums) == len(values):
                nums.sort()
                if nums[-1] - nums[0] + 1 == len(nums):
                    col_match = re.search(r"\b(`?\w+`?)\s+IN\s*\([^)]+\)", query, re.IGNORECASE)
                    if col_match:
                        col_name = col_match.group(1)
                        optimized = re.sub(
                            rf"\b{re.escape(col_name)}\s+IN\s*\([^)]+\)",
                            f"{col_name} BETWEEN {nums[0]} AND {nums[-1]}",
                            query,
                            count=1,
                            flags=re.IGNORECASE,
                        )
                        issue = OptimizationIssue(
                            rule="sequential_in_to_between",
                            severity="medium",
                            title="Convert sequential IN list to BETWEEN",
                            description=f"IN clause contains {len(values)} consecutive integers ({nums[0]}..{nums[-1]}). BETWEEN allows a clean B-Tree range scan.",
                            impact="High - cleaner execution plan and faster range scan",
                        )
                        return (
                            f"IN clause contains {len(values)} sequential values - consider using BETWEEN {nums[0]} AND {nums[-1]} for better performance",
                            optimized,
                            issue,
                            None,
                        )
        except (ValueError, IndexError):
            pass

        issue = OptimizationIssue(
            rule="large_in_clause",
            severity="medium",
            title="Large IN (...) value list detected",
            description=f"IN clause has {len(values)} items. Large value lists inflate parsing/range-optimizer overhead in MySQL.",
            impact="Medium - consider JOIN against a temporary/derived table or chunked queries",
        )
        return (
            f"IN clause contains {len(values)} values - consider using BETWEEN if sequential or breaking into smaller chunks",
            None,
            issue,
            None,
        )

    def _rule_order_by_limit(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        if re.search(r"\bORDER\s+BY\b", query, re.IGNORECASE) and not re.search(r"\bLIMIT\b", query, re.IGNORECASE):
            optimized = query.rstrip().rstrip(";") + " LIMIT 100;"
            issue = OptimizationIssue(
                rule="order_by_without_limit",
                severity="low",
                title="ORDER BY used without LIMIT",
                description="Sorting the entire table without a LIMIT forces MySQL to sort and buffer all matching rows.",
                impact="Medium - bounds filesort memory and response latency",
            )
            return (
                "ORDER BY used without LIMIT - consider adding LIMIT to control result size",
                optimized,
                issue,
                None,
            )
        return None

    def _rule_unnecessary_distinct(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        if re.search(r"\bDISTINCT\b", query, re.IGNORECASE):
            if re.search(r"\bWHERE\s+(?:\w+\.)?id\s*=\s*\d+", query, re.IGNORECASE):
                optimized = re.sub(r"\bDISTINCT\s+", "", query, count=1, flags=re.IGNORECASE)
                issue = OptimizationIssue(
                    rule="unnecessary_distinct",
                    severity="low",
                    title="Redundant DISTINCT with primary key filter",
                    description="Filtering by a unique `id` column guarantees at most one row; DISTINCT triggers an unnecessary deduplication pass.",
                    impact="Low - removes extra sort/temp-table step",
                )
                return (
                    "DISTINCT used with unique constraint - may be unnecessary",
                    optimized,
                    issue,
                    None,
                )
        return None

    def _rule_table_aliases(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        refs = re.findall(r"\bFROM\s+`?(\w+)`?", query, re.IGNORECASE)
        refs.extend(re.findall(r"\bJOIN\s+`?(\w+)`?", query, re.IGNORECASE))
        if len(refs) > 2 and not re.search(r"\bAS\s+\w+", query, re.IGNORECASE):
            optimized = query
            for i, tbl in enumerate(refs):
                alias = chr(97 + (i % 26))
                optimized = re.sub(rf"\b{tbl}\b", f"{tbl} AS {alias}", optimized, count=1)
            issue = OptimizationIssue(
                rule="missing_table_aliases",
                severity="low",
                title="Use explicit table aliases in multi-table joins",
                description=f"{len(refs)} tables are referenced without explicit aliases, reducing readability and risking column ambiguity.",
                impact="Low - improves query clarity and maintainability",
            )
            return (
                "Multiple table references detected - consider using table aliases for clarity",
                optimized,
                issue,
                None,
            )
        return None

    def _rule_leading_wildcard_like(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        if re.search(r"\bLIKE\s+'%[^']*'", query, re.IGNORECASE):
            issue = OptimizationIssue(
                rule="leading_wildcard_like",
                severity="high",
                title="Leading wildcard in LIKE pattern prevents index usage",
                description="Patterns starting with '%' (e.g. LIKE '%abc') force a full table scan in MySQL B-Tree indexes.",
                impact="High - consider prefix search LIKE 'abc%' or a FULLTEXT index",
            )
            return (
                "Leading wildcard LIKE '%...' prevents MySQL B-Tree index usage - consider prefix matching or FULLTEXT index",
                None,
                issue,
                "Consider adding a FULLTEXT index if substring search is required.",
            )
        return None

    def _rule_non_sargable_where(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        m = re.search(r"\bWHERE\b[\s\S]*?\b(YEAR|MONTH|DAY|LOWER|UPPER|DATE)\s*\(\s*`?(\w+)`?\s*\)", query, re.IGNORECASE)
        if m:
            fn, col = m.group(1).upper(), m.group(2)
            issue = OptimizationIssue(
                rule="non_sargable_predicate",
                severity="medium",
                title=f"Function {fn}() wrapped around column `{col}` in WHERE",
                description=f"Applying {fn}({col}) in WHERE disables index lookup on `{col}`.",
                impact="High - rewrite using range comparisons (e.g., >= and <) or a functional index",
            )
            return (
                f"Non-SARGable predicate {fn}({col}) in WHERE disables index usage on `{col}`",
                None,
                issue,
                None,
            )
        return None

    def _rule_index_hints(self, query: str) -> Optional[Tuple[str, Optional[str], OptimizationIssue, Optional[str]]]:
        table_m = re.search(r"\bFROM\s+`?(\w+)`?", query, re.IGNORECASE)
        where_cols = re.findall(r"\b(?:WHERE|AND|OR)\s+(?:\w+\.)?`?(\w+)`?\s*(?:=|>|<|>=|<=|BETWEEN|IN)", query, re.IGNORECASE)
        if where_cols:
            tbl = table_m.group(1) if table_m else "table_name"
            cols = list(dict.fromkeys(where_cols))
            idx_sql = f"CREATE INDEX idx_{tbl}_{'_'.join(cols[:2])} ON {tbl} ({', '.join(cols[:2])});"
            issue = OptimizationIssue(
                rule="index_recommendation",
                severity="low",
                title="Index columns used in WHERE predicates",
                description=f"Predicate column(s) ({', '.join(cols)}) should be backed by an index to avoid full table scans.",
                impact="High on large tables - enables fast index seek/range scan",
            )
            return (
                f"Consider adding appropriate indexes for columns used in WHERE clauses ({', '.join(cols)})",
                None,
                issue,
                idx_sql,
            )
        return None

    def format_query(self, query: str) -> str:
        try:
            statements = sqlglot.transpile(query, read="mysql", write="mysql", pretty=True)
            if statements:
                out = ";\n".join(statements)
                return out + ";" if query.rstrip().endswith(";") else out
        except Exception:
            pass
        return query

    def get_query_complexity(self, query: str) -> QueryComplexity:
        try:
            statements = [s for s in parse(query, read="mysql") if s is not None]
            tables = sum(len(list(s.find_all(exp.Table))) for s in statements)
            joins = sum(len(list(s.find_all(exp.Join))) for s in statements)
            conditions = sum(len(list(s.find_all(exp.Where))) for s in statements)
            subqueries = sum(len(list(s.find_all(exp.Subquery))) for s in statements)
            weight = tables + joins * 2 + subqueries * 3 + conditions
            score: str = "Low" if weight <= 3 else ("Moderate" if weight <= 6 else "High")
            return QueryComplexity(
                tables=tables, joins=joins, conditions=conditions, subqueries=subqueries,
                score=score,  # type: ignore[arg-type]
            )
        except Exception:
            return QueryComplexity()


_analyzer = SQLAnalyzer()


def optimize_mysql(query: str) -> OptimizeResponse:
    """Run SQL Query Doctor analysis & optimization on a MySQL query."""
    return _analyzer.analyze_query(query)
