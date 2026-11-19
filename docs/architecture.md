# Aura Workforce OS (LedgerForge ERP) — Final System Architecture

```mermaid
flowchart TB
    subgraph Clients["External Clients & Reviewers"]
        Browser["Web Browser / Phone (/docs Swagger UI)"]
        CLI["CLI / Smoke Test / Export Scripts"]
        CI["GitHub Actions CI (.github/workflows/ci.yml)"]
    end

    subgraph Cloud["Render Docker Web Service (FastAPI + Uvicorn)"]
        MW["Middleware: Structured JSON Logging + JWT RBAC (ADMIN / HR / EMPLOYEE)"]
        V1["Versioned API Router (/api/v1)"]

        subgraph Modules["Core ERP Modules"]
            HR["HR, Attendance & Leave"]
            PAY["Deterministic Decimal Payroll Engine & Payslip PDF"]
            ACC["Double-Entry Ledger, Invoices & Vendor Expenses"]
            TAX["DB-Driven Tax Slabs & Statutory Reports (PF/ESI/TDS)"]
            REP["Financial Statements (TB, P&L, BS) + 60s TTL Cache"]
            EXP["Streaming CSV / Excel & Incremental Exports"]
        end

        BG["Background Job Worker (18-Month Bulk Payroll Queue)"]
    end

    subgraph DataLayer["Data, Queue & Persistence"]
        PG[("Neon Serverless PostgreSQL (Pooled + Composite Indexes)")]
        REDIS[("Redis Queue / Job Progress State")]
        BAK[("Backup & Fresh Restore Verifier (scripts/backup_restore.py)")]
    end

    Browser -->|HTTPS| MW
    CLI -->|HTTPS| MW
    CI -->|Pytest + Coverage| V1
    MW --> V1
    V1 --> HR & PAY & ACC & TAX & REP & EXP
    V1 -->|202 Accepted| BG
    HR & PAY & ACC & TAX & REP & EXP --> PG
    BG --> REDIS
    BG --> PG
    PG --> BAK
```
