"""Application-wide constants (no magic values elsewhere)."""
import os
from typing import Final

MAX_QUERY_LENGTH: Final[int] = 20_000
MAX_AST_NODES: Final[int] = 3_000
MAX_RA_DEPTH: Final[int] = 40

DIALECT_MYSQL: Final[str] = "mysql"
DIALECT_MONGODB: Final[str] = "mongodb"
ALLOWED_DIALECTS: Final[tuple[str, ...]] = (DIALECT_MYSQL, DIALECT_MONGODB)

_DEFAULT_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
_EXTRA_ORIGINS = [
    o.strip().rstrip("/")
    for o in os.getenv("CORS_ORIGINS", "").split(",")
    if o.strip()
]
CORS_ORIGINS: Final[list[str]] = list(dict.fromkeys(_DEFAULT_ORIGINS + _EXTRA_ORIGINS))
CORS_ORIGIN_REGEX: Final[str] = os.getenv(
    "CORS_ORIGIN_REGEX",
    r"^https://([a-zA-Z0-9-]+\.)*pages\.dev$",
)

STAGE_SQL_INPUT: Final[str] = "sql_input"
STAGE_LEXICAL: Final[str] = "lexical"
STAGE_SYNTAX: Final[str] = "syntax"
STAGE_SEMANTIC: Final[str] = "semantic"
STAGE_RA: Final[str] = "relational_algebra"
STAGE_TRANSPILE: Final[str] = "transpile"
STAGE_OPTIMIZE: Final[str] = "optimize"
STAGE_SCHEMA: Final[str] = "schema"
STAGE_VALIDATION: Final[str] = "validation"
STAGE_SERVER: Final[str] = "server"
PIPELINE_STAGES: Final[tuple[str, ...]] = (
    STAGE_SQL_INPUT, STAGE_LEXICAL, STAGE_SYNTAX, STAGE_SEMANTIC, STAGE_RA,
)

STATUS_SUCCESS: Final[str] = "success"
STATUS_ERROR: Final[str] = "error"
STATUS_SKIPPED: Final[str] = "skipped"
