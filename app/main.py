from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from app.database import Base, engine
from app.routers import departments

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="LedgerForge OS (Aura Workforce)",
    version="0.0.1",
    description="Backend engine for Aura Workforce Payroll & HR."
)

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")

app.include_router(departments.router)

@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "ledgerforge"}
