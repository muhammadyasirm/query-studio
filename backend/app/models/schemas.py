"""Pydantic v2 request/response models. The TypeScript types in
frontend/src/types/api.ts mirror these field for field (snake_case)."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Dialect = Literal["mysql", "mongodb"]
StageState = Literal["success", "error", "skipped"]
TokenCategory = Literal[
    "KEYWORD", "IDENTIFIER", "OPERATOR", "LITERAL_STRING",
    "LITERAL_NUMBER", "PUNCTUATION", "FUNCTION",
]


# ---------- Schema / catalog ----------
class ColumnDef(BaseModel):
    name: str
    data_type: str
    primary_key: bool = False
    nullable: bool = True
    foreign_key: Optional[str] = None  # "table.column"


class TableDef(BaseModel):
    name: str
    columns: list[ColumnDef]


class SchemaDef(BaseModel):
    tables: list[TableDef]


class SchemaInput(BaseModel):
    """Custom schema: either explicit tables (JSON) or CREATE TABLE statements."""
    tables: Optional[list[TableDef]] = None
    create_sql: Optional[str] = None


# ---------- Requests ----------
class CompileRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    sql: str
    dialect: Dialect
    custom_schema: Optional[SchemaInput] = Field(default=None, alias="schema")


class TranspileRequest(BaseModel):
    sql: str
    source_dialect: Dialect
    target_dialect: Dialect


# ---------- Shared structures ----------
class Token(BaseModel):
    type: str
    value: str
    line: int
    column: int
    category: TokenCategory


class AstNode(BaseModel):
    id: str
    node_type: str
    label: str
    value: Optional[str] = None
    children: list["AstNode"] = Field(default_factory=list)


class SemanticCheck(BaseModel):
    status: Literal["pass", "fail", "warn"]
    message: str
    node_id: Optional[str] = None


class ResolvedColumn(BaseModel):
    column: str
    table: str
    data_type: str
    node_id: Optional[str] = None


class SemanticResult(BaseModel):
    valid: bool
    checks: list[SemanticCheck]
    errors: list[SemanticCheck]
    warnings: list[SemanticCheck]
    resolved_columns: list[ResolvedColumn]


class RaNode(BaseModel):
    id: str
    operator: str
    symbol: str
    args: list[str]
    children: list["RaNode"] = Field(default_factory=list)


class RaResult(BaseModel):
    tree: RaNode
    expression: str


class ErrorDetail(BaseModel):
    stage: str
    message: str
    line: Optional[int] = None
    column: Optional[int] = None
    hint: Optional[str] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# ---------- Responses ----------
class SqlInputInfo(BaseModel):
    sql: str
    length: int
    line_count: int
    dialect: Dialect


class StageStatus(BaseModel):
    sql_input: StageState
    lexical: StageState
    syntax: StageState
    semantic: StageState
    relational_algebra: StageState


class CompileResponse(BaseModel):
    sql_input: SqlInputInfo
    tokens: Optional[list[Token]] = None
    ast: Optional[AstNode] = None
    semantic: Optional[SemanticResult] = None
    relational_algebra: Optional[RaResult] = None
    stage_status: StageStatus
    errors: list[ErrorDetail] = Field(default_factory=list)


class LexResponse(BaseModel):
    tokens: list[Token]


class ParseResponse(BaseModel):
    ast: AstNode


class TranspileResponse(BaseModel):
    original: str
    converted: str
    changes: list[str]
    warnings: list[str]


class OptimizeRequest(BaseModel):
    query: str
    dialect: Literal["mysql"] = "mysql"


class OptimizationIssue(BaseModel):
    rule: str
    severity: Literal["high", "medium", "low"]
    title: str
    description: str
    impact: str


class QueryComplexity(BaseModel):
    tables: int = 0
    joins: int = 0
    conditions: int = 0
    subqueries: int = 0
    score: Literal["Low", "Moderate", "High"] = "Low"


class OptimizeResponse(BaseModel):
    errors: list[str]
    warnings: list[str]
    suggestions: list[OptimizationIssue]
    optimized_query: str
    formatted_query: str
    complexity: QueryComplexity
    is_optimized: bool
    index_recommendations: list[str]


class HealthResponse(BaseModel):
    status: str
