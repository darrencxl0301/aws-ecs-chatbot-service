"""Liveness and readiness endpoints.

/healthz is what the load balancer uses. It deliberately does not touch the database, so a
database incident does not make ECS replace healthy tasks. /readyz checks the database and is
used by the post-deploy smoke test.
"""

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.api.deps import SessionFactoryDep

router = APIRouter()
logger = logging.getLogger(__name__)


# async on purpose: it runs on the event loop, not in the worker thread pool that the blocking
# database routes share, so a flood of /chat requests cannot queue the load balancer's check behind
# them and get a healthy task replaced.
@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(factory: SessionFactoryDep) -> JSONResponse:
    try:
        with factory() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("readiness check failed")
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ready"})
