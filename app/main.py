from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.routers import (
    attendance,
    auth,
    departments,
    employees,
    expenses,
    exports,
    financial_reports,
    invoices,
    jobs,
    ledger,
    payroll_runs,
    payslips,
    salaries,
    tax_statutory,
)
from app.routers.auth import check_route_rbac
from app.openapi_examples import configure_openapi_with_examples

# Configure structured JSON logger (LF-18)
logger = logging.getLogger("ledgerforge.structured")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

RECENT_JSON_LOGS: List[Dict[str, Any]] = []

# Create all database tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Aura Workforce OS (LedgerForge ERP API)",
    description="Zenith Nova Technologies — Enterprise HR, Payroll, Accounting & Statutory Compliance API",
    version="1.0.0-rc1",
)


@app.middleware("http")
async def structured_json_logging_and_rbac_middleware(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        denial = check_route_rbac(request)
        if denial is not None:
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            log_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "WARNING",
                "event": "http_request",
                "method": request.method,
                "path": request.url.path,
                "status_code": getattr(denial, "status_code", 401),
                "duration_ms": duration_ms,
            }
            RECENT_JSON_LOGS.append(log_entry)
            if len(RECENT_JSON_LOGS) > 500:
                RECENT_JSON_LOGS.pop(0)
            logger.info(json.dumps(log_entry))
            return denial
    except HTTPException as exc:
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": "WARNING",
            "event": "http_request",
            "method": request.method,
            "path": request.url.path,
            "status_code": exc.status_code,
            "duration_ms": duration_ms,
        }
        RECENT_JSON_LOGS.append(log_entry)
        if len(RECENT_JSON_LOGS) > 500:
            RECENT_JSON_LOGS.pop(0)
        logger.info(json.dumps(log_entry))
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    response = await call_next(request)
    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    log_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": "INFO" if response.status_code < 400 else "ERROR",
        "event": "http_request",
        "method": request.method,
        "path": request.url.path,
        "status_code": response.status_code,
        "duration_ms": duration_ms,
    }
    RECENT_JSON_LOGS.append(log_entry)
    if len(RECENT_JSON_LOGS) > 500:
        RECENT_JSON_LOGS.pop(0)
    logger.info(json.dumps(log_entry))
    return response


def _check_db_health(db: Session, api_prefix: str = "/") -> JSONResponse:
    """Task 18 Item 4: Execute SELECT 1 against database; return 503 if database fails."""
    t0 = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if api_prefix == "/":
            content = {"status": "healthy", "service": "ledgerforge"}
        else:
            content = {
                "status": "healthy",
                "service": "Aura Workforce OS (LedgerForge API)",
                "version": "1.0.0-rc1",
                "api_prefix": api_prefix,
                "database": "connected",
                "db_latency_ms": latency_ms,
            }
        return JSONResponse(status_code=200, content=content)
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "service": "Aura Workforce OS (LedgerForge API)",
                "version": "1.0.0-rc1",
                "api_prefix": api_prefix,
                "database": "disconnected",
                "error": str(exc),
            },
        )


ALL_ROUTERS = [
    departments.router,
    employees.router,
    salaries.router,
    attendance.router,
    payslips.router,
    ledger.router,
    invoices.router,
    expenses.router,
    payroll_runs.router,
    auth.router,
    tax_statutory.router,
    financial_reports.router,
    jobs.router,
    exports.router,
]

# Task 16 Item 2: Mount all routes under /api/v1
api_v1_router = APIRouter(prefix="/api/v1")
for r in ALL_ROUTERS:
    api_v1_router.include_router(r)


@api_v1_router.get("/health", tags=["Health"])
def health_check_v1(db: Session = Depends(get_db)):
    return _check_db_health(db, api_prefix="/api/v1")


app.include_router(api_v1_router)

# Keep backward-compatible root routes active so all Phase 1-3 tests continue to pass
for r in ALL_ROUTERS:
    app.include_router(r, include_in_schema=False)


@app.get("/", tags=["Root"])
def read_root():
    return RedirectResponse(url="/docs")


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    return _check_db_health(db, api_prefix="/")


# Task 19 Item 3: Ensure every endpoint in /docs has realistic examples
configure_openapi_with_examples(app)
