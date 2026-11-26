"""FastAPI application: CORS, centralized error handling, routers."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import routes_compiler, routes_optimizer, routes_transpiler
from app.core.config import CORS_ORIGIN_REGEX, CORS_ORIGINS, STAGE_SERVER, STAGE_VALIDATION
from app.core.errors import PipelineError
from app.models.schemas import ErrorDetail, ErrorResponse

app = FastAPI(title="SQL & MongoDB Compiler, Optimizer & Transpiler", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(routes_compiler.router)
app.include_router(routes_transpiler.router)
app.include_router(routes_optimizer.router)


@app.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "service": "QueryStudio API", "health": "/api/health", "docs": "/docs"}


def _error(status: int, detail: ErrorDetail) -> JSONResponse:
    return JSONResponse(status_code=status, content=ErrorResponse(error=detail).model_dump())


@app.exception_handler(PipelineError)
async def pipeline_error_handler(_: Request, exc: PipelineError) -> JSONResponse:
    return _error(exc.status_code, exc.to_detail())


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {"loc": [], "msg": "invalid request"}
    loc = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    return _error(422, ErrorDetail(stage=STAGE_VALIDATION,
                                   message=f"Invalid request: {loc}: {first.get('msg')}",
                                   hint="Dialect must be 'mysql' or 'mongodb'; query/sql must be a string."))


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(exc.status_code, ErrorDetail(stage=STAGE_SERVER, message=str(exc.detail)))


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return _error(500, ErrorDetail(stage=STAGE_SERVER, message=f"Unexpected server error: {exc}"))
