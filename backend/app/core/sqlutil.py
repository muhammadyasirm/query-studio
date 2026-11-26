"""Small helpers that hide sqlglot version differences."""
from typing import Any, Iterator, Optional

from sqlglot import exp

SET_OPERATIONS = (exp.Union, exp.Except, exp.Intersect)
QUERY_TYPES = (exp.Select,) + SET_OPERATIONS


def get_arg(node: exp.Expression, *names: str) -> Optional[Any]:
    """Return the first non-empty arg among ``names`` (handles key renames)."""
    for name in names:
        value = node.args.get(name)
        if value is None or value is False:
            continue
        if isinstance(value, list) and not value:
            continue
        return value
    return None


def child_expressions(node: exp.Expression) -> Iterator[exp.Expression]:
    """Yield every direct child expression of ``node``."""
    for value in node.args.values():
        if isinstance(value, exp.Expression):
            yield value
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, exp.Expression):
                    yield item


def set_op_name(node: exp.Expression) -> str:
    """UNION / UNION ALL / INTERSECT / EXCEPT label for a set operation."""
    name = type(node).__name__.upper()
    return name if node.args.get("distinct") else f"{name} ALL"
