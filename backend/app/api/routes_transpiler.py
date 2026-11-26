"""Dialect converter endpoint."""
from fastapi import APIRouter

from app.core.transpiler import transpile_sql
from app.models.schemas import TranspileRequest, TranspileResponse

router = APIRouter(prefix="/api")


@router.post("/transpile", response_model=TranspileResponse)
def transpile_endpoint(req: TranspileRequest) -> TranspileResponse:
    return transpile_sql(req.sql, req.source_dialect, req.target_dialect)
