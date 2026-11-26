"""Compiler stage endpoints."""
from fastapi import APIRouter

from app.core.catalog import DEFAULT_SCHEMA
from app.core.pipeline import compile_query, run_lex, run_parse, run_ra, run_semantic
from app.models.schemas import (CompileRequest, CompileResponse, HealthResponse, LexResponse,
                                ParseResponse, RaResult, SchemaDef, SemanticResult)

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/schema/default", response_model=SchemaDef)
def default_schema() -> SchemaDef:
    return DEFAULT_SCHEMA


@router.post("/compile", response_model=CompileResponse)
def compile_endpoint(req: CompileRequest) -> CompileResponse:
    return compile_query(req)


@router.post("/lex", response_model=LexResponse)
def lex_endpoint(req: CompileRequest) -> LexResponse:
    return LexResponse(tokens=run_lex(req))


@router.post("/parse", response_model=ParseResponse)
def parse_endpoint(req: CompileRequest) -> ParseResponse:
    return ParseResponse(ast=run_parse(req).ast)


@router.post("/semantic", response_model=SemanticResult)
def semantic_endpoint(req: CompileRequest) -> SemanticResult:
    return run_semantic(req)


@router.post("/relational-algebra", response_model=RaResult)
def ra_endpoint(req: CompileRequest) -> RaResult:
    return run_ra(req)
