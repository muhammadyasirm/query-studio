"""MySQL Query Optimizer endpoints (SQL Query Doctor integration)."""
from fastapi import APIRouter

from app.core.optimizer import optimize_mysql
from app.models.schemas import OptimizeRequest, OptimizeResponse

router = APIRouter(prefix="/api")


@router.post("/optimize", response_model=OptimizeResponse)
def optimize_endpoint(req: OptimizeRequest) -> OptimizeResponse:
    return optimize_mysql(req.query)


@router.post("/analyze-query", response_model=OptimizeResponse)
def analyze_query_alias(req: OptimizeRequest) -> OptimizeResponse:
    """Compatibility alias matching sql-query-doctor's /analyze-query route."""
    return optimize_mysql(req.query)
