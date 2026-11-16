from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from app.database import engine, Base
from app.routers import (
    departments,
    employees,
    salaries,
    attendance,
    payslips,
    ledger,
    invoices,
    expenses,
    payroll_runs,
    auth,
    tax_statutory,
    financial_reports,
    jobs,
)
from app.routers.auth import check_route_rbac

# Create all database tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="LedgerForge ERP API (Aura Workforce OS)",
    description="Zenith Nova Technologies — Enterprise HR, Payroll, Accounting & Statutory Compliance API",
    version="1.0.0-rc1",
)


@app.middleware("http")
async def rbac_security_middleware(request: Request, call_next):
    try:
        denial = check_route_rbac(request)
        if denial is not None:
            return denial
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)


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
]

# Task 16 Item 2: Mount all routes under /api/v1
api_v1_router = APIRouter(prefix="/api/v1")
for r in ALL_ROUTERS:
    api_v1_router.include_router(r)


@api_v1_router.get("/health", tags=["Health"])
def health_check_v1():
    return {"status": "healthy", "service": "LedgerForge API", "version": "1.0.0-rc1", "api_prefix": "/api/v1"}


app.include_router(api_v1_router)

# Keep backward-compatible root routes active so all Phase 1-3 tests continue to pass
for r in ALL_ROUTERS:
    app.include_router(r, include_in_schema=False)


@app.get("/", tags=["Root"])
def read_root():
    return RedirectResponse(url="/docs")


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "ledgerforge"}
