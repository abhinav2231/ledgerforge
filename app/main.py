from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from app.routers import attendance, departments, employees, expenses, invoices, ledger, payroll_runs, payslips, salaries

app = FastAPI(
    title="LedgerForge OS (Aura Workforce)",
    version="0.0.1",
    description="Backend engine for Aura Workforce Payroll & HR.",
)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


app.include_router(departments.router)
app.include_router(employees.router)
app.include_router(salaries.router)
app.include_router(attendance.router)
app.include_router(payslips.router)
app.include_router(ledger.router)
app.include_router(invoices.router)
app.include_router(expenses.router)
app.include_router(payroll_runs.router)


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "ledgerforge"}
