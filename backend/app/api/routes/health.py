from fastapi import APIRouter, Response
from sqlalchemy import text

from app.api.deps import DbSession

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def liveness() -> dict[str, str]:
    """The service is running. It does not check anything else."""
    return {"status": "ok"}


@router.get("/ready")
def readiness(db: DbSession, response: Response) -> dict[str, str]:
    """The service can reach the database it needs."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "unavailable", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}
