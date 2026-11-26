"""Orchestrates the five compiler stages and handles stage failures."""
from typing import Optional

from app.core.catalog import resolve_catalog
from app.core.config import (MAX_QUERY_LENGTH, PIPELINE_STAGES, STAGE_LEXICAL, STAGE_RA,
                             STAGE_SEMANTIC, STAGE_SQL_INPUT, STAGE_SYNTAX, STATUS_ERROR,
                             STATUS_SKIPPED, STATUS_SUCCESS)
from app.core.errors import PipelineError
from app.core.lexer import tokenize
from app.core.mongodb import ParsedMql, analyze_mql, build_mql_ra, parse_mql
from app.core.parser import ParsedQuery, parse_sql
from app.core.relational_algebra import build_relational_algebra
from app.core.semantic import analyze
from app.models.schemas import (CompileRequest, CompileResponse, ErrorDetail, RaResult,
                                SemanticResult, SqlInputInfo, StageStatus, Token)


def validate_query(sql: str) -> str:
    """Reject empty or over-long queries."""
    if sql is None or not sql.strip():
        raise PipelineError(STAGE_SQL_INPUT, "The query is empty.",
                            hint="Type or paste a SQL query, then press Compile.")
    if len(sql) > MAX_QUERY_LENGTH:
        raise PipelineError(STAGE_SQL_INPUT,
                            f"Query is too long ({len(sql)} characters; max {MAX_QUERY_LENGTH}).",
                            hint="Shorten the query or split it into several queries.")
    return sql


def _guard(stage: str, fn, *args):
    """Run a stage; convert unexpected exceptions to PipelineError."""
    try:
        return fn(*args)
    except PipelineError:
        raise
    except RecursionError as exc:
        raise PipelineError(stage, "Query is nested too deeply.") from exc
    except Exception as exc:  # defensive: never leak a 500 for user input
        raise PipelineError(stage, f"Internal error in {stage} stage: {exc}") from exc


def run_lex(req: CompileRequest) -> list[Token]:
    return _guard(STAGE_LEXICAL, tokenize, validate_query(req.sql), req.dialect)


def run_parse(req: CompileRequest) -> ParsedQuery | ParsedMql:
    sql = validate_query(req.sql)
    _guard(STAGE_LEXICAL, tokenize, sql, req.dialect)  # lexical errors surface first
    if req.dialect == "mongodb":
        return _guard(STAGE_SYNTAX, parse_mql, sql)
    return _guard(STAGE_SYNTAX, parse_sql, sql, req.dialect)


def run_semantic(req: CompileRequest, parsed: Optional[ParsedQuery | ParsedMql] = None) -> SemanticResult:
    parsed = parsed or run_parse(req)
    catalog = resolve_catalog(req.custom_schema, "mysql" if req.dialect == "mongodb" else req.dialect)
    if isinstance(parsed, ParsedMql):
        return _guard(STAGE_SEMANTIC, analyze_mql, parsed, catalog)
    return _guard(STAGE_SEMANTIC, analyze, parsed, catalog, req.dialect)


def run_ra(req: CompileRequest, parsed: Optional[ParsedQuery | ParsedMql] = None) -> RaResult:
    parsed = parsed or run_parse(req)
    if isinstance(parsed, ParsedMql):
        return _guard(STAGE_RA, build_mql_ra, parsed)
    return _guard(STAGE_RA, build_relational_algebra, parsed, req.dialect)


def compile_query(req: CompileRequest) -> CompileResponse:
    """Run all stages; a failed stage is 'error' and later ones 'skipped'."""
    sql = validate_query(req.sql)
    status = {stage: STATUS_SKIPPED for stage in PIPELINE_STAGES}
    status[STAGE_SQL_INPUT] = STATUS_SUCCESS
    response = CompileResponse(
        sql_input=SqlInputInfo(sql=sql, length=len(sql), line_count=sql.count("\n") + 1,
                               dialect=req.dialect),
        stage_status=StageStatus(**status), errors=[])

    def finish() -> CompileResponse:
        response.stage_status = StageStatus(**status)
        return response

    try:
        response.tokens = _guard(STAGE_LEXICAL, tokenize, sql, req.dialect)
        status[STAGE_LEXICAL] = STATUS_SUCCESS
    except PipelineError as exc:
        status[STAGE_LEXICAL] = STATUS_ERROR
        response.errors.append(exc.to_detail())
        return finish()
    try:
        if req.dialect == "mongodb":
            parsed: ParsedQuery | ParsedMql = _guard(STAGE_SYNTAX, parse_mql, sql)
        else:
            parsed = _guard(STAGE_SYNTAX, parse_sql, sql, req.dialect)
        response.ast = parsed.ast
        status[STAGE_SYNTAX] = STATUS_SUCCESS
    except PipelineError as exc:
        status[STAGE_SYNTAX] = STATUS_ERROR
        response.errors.append(exc.to_detail())
        return finish()
    try:
        response.semantic = run_semantic(req, parsed)
    except PipelineError as exc:
        status[STAGE_SEMANTIC] = STATUS_ERROR
        response.errors.append(exc.to_detail())
        return finish()
    if not response.semantic.valid:
        status[STAGE_SEMANTIC] = STATUS_ERROR
        first = response.semantic.errors[0]
        response.errors.append(ErrorDetail(stage=STAGE_SEMANTIC, message=first.message,
                                           hint="See the Semantic Analysis step for every failed check."))
        return finish()
    status[STAGE_SEMANTIC] = STATUS_SUCCESS
    try:
        response.relational_algebra = run_ra(req, parsed)
        status[STAGE_RA] = STATUS_SUCCESS
    except PipelineError as exc:
        status[STAGE_RA] = STATUS_ERROR
        response.errors.append(exc.to_detail())
    return finish()
