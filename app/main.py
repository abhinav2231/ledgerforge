from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from app.routers import (
    attendance,
    auth,
    departments,
    employees,
    expenses,
    invoices,
    ledger,
    payroll_runs,
    payslips,
    salaries,
    tax_statutory,
    financial_reports,
)
from app.routers.auth import check_route_rbac

app = FastAPI(
    title="LedgerForge OS (Aura Workforce)",
    version="0.0.1",
    description="Backend engine for Aura Workforce Payroll & HR.",
)


@app.middleware("http")
async def rbac_security_middleware(request: Request, call_next):
    denial = check_route_rbac(request)
    if denial is not None:
        return denial
    return await call_next(request)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


app.include_router(auth.router)
app.include_router(departments.router)
app.include_router(employees.router)
app.include_router(salaries.router)
app.include_router(attendance.router)
app.include_router(payslips.router)
app.include_router(ledger.router)
app.include_router(invoices.router)
app.include_router(expenses.router)
app.include_router(payroll_runs.router)
app.include_router(tax_statutory.router)
app.include_router(financial_reports.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "ledgerforge"}
