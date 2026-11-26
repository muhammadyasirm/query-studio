"""Syntax analysis: parse with sqlglot and convert to the clean JSON AST."""
import re
from dataclasses import dataclass, field
from typing import Iterator, Optional

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError

from app.core.config import MAX_AST_NODES, STAGE_SYNTAX
from app.core.errors import PipelineError
from app.core.sqlutil import QUERY_TYPES, SET_OPERATIONS, get_arg, set_op_name
from app.models.schemas import AstNode

_LEAF_TYPES = (exp.Column, exp.Identifier, exp.Literal, exp.Star, exp.Null,
               exp.Boolean, exp.Table, exp.DataType, exp.Var)
_SELECT_ORDER = ["from", "from_", "joins", "laterals", "where", "group", "having",
                 "qualify", "windows", "order", "limit", "offset"]
_LABELS = {
    "Select": "SELECT", "From": "FROM", "Where": "WHERE", "Group": "GROUP BY",
    "Having": "HAVING", "Order": "ORDER BY", "Limit": "LIMIT", "Offset": "OFFSET",
    "Join": "JOIN", "With": "WITH", "CTE": "CTE", "Subquery": "SUBQUERY",
    "Alias": "AS", "Ordered": "ORDER KEY", "Distinct": "DISTINCT", "Star": "*",
    "EQ": "Equals", "NEQ": "Not equals", "GT": "Greater than", "GTE": "Greater or equal",
    "LT": "Less than", "LTE": "Less or equal", "And": "AND", "Or": "OR", "Not": "NOT",
    "Add": "Add", "Sub": "Subtract", "Mul": "Multiply", "Div": "Divide", "Mod": "Modulo",
    "Like": "LIKE", "ILike": "ILIKE", "In": "IN", "Between": "BETWEEN", "Is": "IS",
    "Paren": "( )", "DPipe": "Concat (||)", "TableAlias": "Table alias",
}
_OPERATORS = {exp.EQ: "=", exp.NEQ: "<>", exp.GT: ">", exp.GTE: ">=", exp.LT: "<",
              exp.LTE: "<=", exp.Add: "+", exp.Sub: "-", exp.Mul: "*", exp.Div: "/",
              exp.Mod: "%", exp.And: "AND", exp.Or: "OR", exp.DPipe: "||",
              exp.Like: "LIKE", exp.In: "IN", exp.Between: "BETWEEN", exp.Is: "IS"}


@dataclass
class ParsedQuery:
    """sqlglot tree + JSON AST + mapping from sqlglot node identity to AST id."""
    expression: exp.Expression
    ast: AstNode
    node_ids: dict[int, str] = field(default_factory=dict)
    node_count: int = 0


def _iter_exprs(value: object) -> Iterator[exp.Expression]:
    if isinstance(value, exp.Expression):
        yield value
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, exp.Expression):
                yield item


class _AstBuilder:
    def __init__(self, dialect: str) -> None:
        self.dialect = dialect
        self.counter = 0
        self.node_ids: dict[int, str] = {}

    def _new_id(self, expr: Optional[exp.Expression] = None) -> str:
        self.counter += 1
        if self.counter > MAX_AST_NODES:
            raise PipelineError(STAGE_SYNTAX,
                                f"Query is too large to visualise (over {MAX_AST_NODES} AST nodes).",
                                hint="Simplify the query or split it into smaller parts.")
        node_id = f"n{self.counter}"
        if expr is not None:
            self.node_ids[id(expr)] = node_id
        return node_id

    def build(self, expr: exp.Expression) -> AstNode:
        node_id = self._new_id(expr)
        children = [] if isinstance(expr, _LEAF_TYPES) else self._children(expr)
        return AstNode(id=node_id, node_type=type(expr).__name__, label=self._label(expr),
                       value=self._value(expr), children=children)

    def _children(self, expr: exp.Expression) -> list[AstNode]:
        out: list[AstNode] = []
        items = list(expr.args.items())
        if isinstance(expr, exp.Select):
            with_ = get_arg(expr, "with", "with_")
            if with_ is not None:
                out.append(self.build(with_))
            projections = expr.args.get("expressions") or []
            if projections:
                pid = self._new_id()
                out.append(AstNode(id=pid, node_type="Projections", label="SELECT LIST",
                                   children=[self.build(p) for p in projections]))
            items = [(k, v) for k, v in items if k not in ("with", "with_", "expressions")]
            items.sort(key=lambda kv: _SELECT_ORDER.index(kv[0]) if kv[0] in _SELECT_ORDER else 99)
        for _key, value in items:
            for child in _iter_exprs(value):
                out.append(self.build(child))
        return out

    def _label(self, expr: exp.Expression) -> str:
        if isinstance(expr, exp.Anonymous):
            return str(expr.name).upper()
        if isinstance(expr, SET_OPERATIONS):
            return set_op_name(expr)
        if isinstance(expr, exp.Func):
            try:
                return expr.sql_name()
            except Exception:  # pragma: no cover - defensive
                pass
        name = type(expr).__name__
        return _LABELS.get(name, name)

    def _value(self, expr: exp.Expression) -> Optional[str]:
        if isinstance(expr, exp.Literal):
            return f"'{expr.this}'" if expr.is_string else str(expr.this)
        if isinstance(expr, (exp.Column, exp.Table, exp.DataType)):
            return expr.sql(dialect=self.dialect)
        if isinstance(expr, exp.Identifier):
            return expr.name
        if isinstance(expr, exp.Star):
            return "*"
        if isinstance(expr, exp.Null):
            return "NULL"
        if isinstance(expr, exp.Boolean):
            return "TRUE" if expr.this else "FALSE"
        if isinstance(expr, exp.Var):
            return str(expr.this)
        if isinstance(expr, (exp.Alias, exp.Subquery)):
            return expr.alias or None
        if isinstance(expr, exp.Join):
            return " ".join(p for p in (expr.side, expr.kind, "JOIN") if p)
        if isinstance(expr, exp.Select) and expr.args.get("distinct"):
            return "DISTINCT"
        return _OPERATORS.get(type(expr))


def _hint(description: str, highlight: str) -> str:
    d = description.lower()
    near = f" near '{highlight}'" if highlight else ""
    if "expecting )" in d:
        return "A closing parenthesis ')' is missing or parentheses are unbalanced."
    if "required keyword" in d or "missing for" in d:
        return f"An operand or clause is missing{near}; an expression was expected."
    if "invalid expression" in d or "unexpected token" in d:
        return f"Unexpected token{near}. Check keyword spelling (FROM, WHERE, ...) and clause order."
    return f"Check the syntax{near}."


def _to_pipeline_error(exc: ParseError) -> PipelineError:
    errors = exc.errors or []
    if not errors:
        return PipelineError(STAGE_SYNTAX, f"Syntax error: {str(exc).splitlines()[0]}")
    first = errors[0]
    description = str(first.get("description") or "Invalid syntax")
    highlight = str(first.get("highlight") or "")
    line, col = first.get("line"), first.get("col")
    column = max(1, col - len(highlight) + 1) if isinstance(col, int) and highlight else col
    return PipelineError(STAGE_SYNTAX, f"Syntax error: {description}", line, column,
                         _hint(description, highlight))


def parse_sql(sql: str, dialect: str) -> ParsedQuery:
    """Parse ``sql`` and build the JSON AST."""
    try:
        expression = sqlglot.parse_one(sql, read=dialect)
    except ParseError as exc:
        raise _to_pipeline_error(exc) from exc
    except TokenError as exc:
        raise PipelineError(STAGE_SYNTAX, f"Syntax error: {str(exc).splitlines()[0]}") from exc
    except RecursionError as exc:
        raise PipelineError(STAGE_SYNTAX, "Query is nested too deeply to parse.") from exc
    if expression is None or not isinstance(expression, QUERY_TYPES + (exp.Subquery,)):
        found = type(expression).__name__ if expression is not None else "nothing"
        raise PipelineError(
            STAGE_SYNTAX, f"Only SELECT queries are supported (found {found}).",
            hint="Use SELECT, optionally with WITH (CTE) or UNION/INTERSECT/EXCEPT.")
    builder = _AstBuilder(dialect)
    try:
        ast = builder.build(expression)
    except RecursionError as exc:
        raise PipelineError(STAGE_SYNTAX, "Query is nested too deeply to visualise.") from exc
    return ParsedQuery(expression, ast, builder.node_ids, builder.counter)
