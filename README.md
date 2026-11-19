# Aura Workforce OS (LedgerForge ERP) — Zenith Nova Technologies

**Intern:** Abhinav P  
**Intern ID:** GM00030  
**Track:** Python Developer Internship  
**Project:** Aura Workforce OS (LedgerForge ERP)  
**Repository:** Consolidated 4-Phase ERP Project (`phase-1` to `phase-4`)  
**Live Production API:** [https://aura-workforce-ledgerforge.onrender.com/docs](https://aura-workforce-ledgerforge.onrender.com/docs)  
**GitHub Repository:** [https://github.com/abhinav2231/ledgerforge](https://github.com/abhinav2231/ledgerforge)  

---

## 🌐 Live Production Deployment

| Service | Endpoint / Link | Status |
| :--- | :--- | :--- |
| **Interactive API Documentation (Swagger UI)** | [https://aura-workforce-ledgerforge.onrender.com/docs](https://aura-workforce-ledgerforge.onrender.com/docs) | 🟢 **Live** |
| **Alternative API Reference (ReDoc)** | [https://aura-workforce-ledgerforge.onrender.com/redoc](https://aura-workforce-ledgerforge.onrender.com/redoc) | 🟢 **Live** |
| **Health Check Endpoint** | [https://aura-workforce-ledgerforge.onrender.com/api/v1/health](https://aura-workforce-ledgerforge.onrender.com/api/v1/health) | 🟢 **200 OK** |
| **Cloud Hosting Platform** | Render Web Service (Docker Runtime) + Neon Serverless PostgreSQL | 🟢 **Active** |
| **Automated Production Smoke Test** | `python scripts/smoke_test.py --url https://aura-workforce-ledgerforge.onrender.com` | 🟢 **5/5 PASS** |
| **Automated Test Suite Coverage** | `pytest -v` (82 tests across Phases 1–4, 100% green) | 🟢 **82/82 PASS** |
| **Validation Vault Integrity Checks** | `python scripts/export_live_data.py` (verify_ledgerforge.py) | 🟢 **5/5 PASS** |

---

## 🏛️ System Architecture

See [docs/architecture.md](file:///c:/Users/abhin/Downloads/ledgerforge/docs/architecture.md) for the complete multi-tier architecture diagram.

```mermaid
flowchart TB
    subgraph Clients["External Clients & Reviewers"]
        Browser["Web Browser / Phone (/docs Swagger UI)"]
        CLI["CLI / Smoke Test / Export Scripts"]
        CI["GitHub Actions CI (.github/workflows/ci.yml)"]
    end

    subgraph Cloud["Render Docker Web Service (FastAPI + Uvicorn)"]
        MW["Middleware: Structured JSON Logging + JWT RBAC"]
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

---

## 📂 Repository Structure

```text
ledgerforge/
├── README.md          # Beginner-friendly overview, architecture & 10 copy-paste examples
├── Dockerfile         # Production Python 3.11 container with zero secrets embedded
├── docker-compose.yml # 1-command local stack: API + PostgreSQL + Redis
├── render.yaml        # Render.com cloud deployment blueprint
├── app/               # Unified FastAPI application (/api/v1)
├── data/              # Portable CSV dataset (745 employees, 18 payroll runs)
├── docs/              # Mermaid architecture, benchmarks, export & check evidence
├── scripts/           # Seed loader, smoke test, benchmark, backup/restore, export verifiers
├── tests/             # Automated pytest suite (82 tests across Phases 1-4)
├── 04_Validation_Vault/ # Official integrity checker & benchmark data
└── phase-1/ ... phase-4/ # Consolidated phase folders for technical review
```

---

## 🚀 Quick Start (Beginner-Proof Setup Guide)

### Option A: One-Command Docker Start (Recommended)
*Prerequisites: Docker Desktop installed and running.*
```bash
git clone https://github.com/abhinav2231/ledgerforge.git
cd ledgerforge
docker compose up --build
```
Wait ~20 seconds for database seeding to complete, then open **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)**.

---

### Option B: Local Python Start (Windows PowerShell / macOS / Linux)
*Prerequisites: Python 3.11+ installed.*

```powershell
# 1. Clone and enter repository
git clone https://github.com/abhinav2231/ledgerforge.git
cd ledgerforge

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # macOS/Linux: source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Copy environment configuration
Copy-Item .env.example .env   # macOS/Linux: cp .env.example .env

# 5. Initialize tables and load seed dataset
python -c "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"
python -m scripts.seed_loader

# 6. Start the server
uvicorn app.main:app --reload
```
Open **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)** to access the interactive Swagger UI.

---

## 💻 10 Copy-Paste API Examples

*Replace `https://aura-workforce-ledgerforge.onrender.com` with `http://127.0.0.1:8000` when running locally.*

### 1. Check API & Live Database Health
```bash
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/health
```

### 2. Log In as Admin & Get a 30-Minute JWT Token
```bash
curl -s -X POST https://aura-workforce-ledgerforge.onrender.com/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "USR-0001", "password": "Password@123"}'
```

### 3. List Paginated Employees (Page 1, 5 Records)
```bash
curl -s "https://aura-workforce-ledgerforge.onrender.com/api/v1/employees?skip=0&limit=5"
```

### 4. View Live Payroll Calculation & Payslip JSON for EMP-0002 (April 2025)
```bash
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/payslips/EMP-0002/PR-2025-04
```

### 5. Download Native PDF Payslip for EMP-0002
```bash
curl -s -o payslip_EMP-0002.pdf https://aura-workforce-ledgerforge.onrender.com/api/v1/payslips/EMP-0002/PR-2025-04/pdf
```

### 6. Fetch Cached Trial Balance Financial Statement (Debits = Credits)
```bash
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/reports/trial-balance
```

### 7. Fetch Profit & Loss and Balance Sheet Statements
```bash
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/reports/profit-and-loss
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/reports/balance-sheet
```

### 8. Trigger 18-Month Bulk Payroll Background Job & Check Progress
```bash
# Trigger asynchronous bulk payroll calculation:
curl -s -X POST https://aura-workforce-ledgerforge.onrender.com/api/v1/jobs/payroll-bulk

# Check job progress using the returned job_id (e.g., JOB-A1B2C3D4):
curl -s https://aura-workforce-ledgerforge.onrender.com/api/v1/jobs/JOB-A1B2C3D4
```

### 9. Stream Full Payroll Export as CSV or Excel (.xlsx) with Date Filters
```bash
# Stream payroll CSV:
curl -s -o payroll_2025.csv "https://aura-workforce-ledgerforge.onrender.com/api/v1/exports/payroll?format=csv&start_date=2025-04-01&end_date=2025-12-31"

# Stream general ledger Excel (.xlsx):
curl -s -o ledger_2025.xlsx "https://aura-workforce-ledgerforge.onrender.com/api/v1/exports/ledger?format=xlsx&start_date=2025-04-01&end_date=2025-06-30"
```

### 10. Fetch Incremental Delta Export (Only Changes Since a Date)
```bash
curl -s "https://aura-workforce-ledgerforge.onrender.com/api/v1/exports/incremental?since=2026-08-01"
```

---

## 🧪 Verification & Operational Test Commands

```powershell
# 1. Run complete automated test suite (82 tests across Phases 1–4)
pytest tests/ -v

# 2. Run production smoke test against live deployment
python scripts/smoke_test.py --url https://aura-workforce-ledgerforge.onrender.com

# 3. Run performance profiler & composite index benchmark
python scripts/benchmark_performance.py

# 4. Run database backup & fresh restore row-count verification
python scripts/backup_restore.py

# 5. Verify exported payroll CSV matches all 7,340 official rows
python scripts/verify_day19_exports.py

# 6. Run official Validation Vault integrity checker
python scripts/export_live_data.py
```
