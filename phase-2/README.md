# Aura Workforce OS (LedgerForge ERP) — Zenith Nova Technologies

**Intern:** Abhinav P  
**Intern ID:** GM00030  
**Track:** Python Developer Internship  
**Project:** Aura Workforce OS (LedgerForge ERP)  
**Phase:** Phase 2 (Days 6–10): Attendance/Leave, Statutory Payroll Engine (100% Match), Payslips, Ledger & Invoices  

> High-performance, clean-architecture backend engine for modern workforce management, organizational hierarchy, and payroll operations.

---

## 🌟 Overview

**LedgerForge OS** powers the workforce data plane for Aura Workforce. It provides a modular, type-safe API designed for managing departments, roles, employee lifecycles, and assignment histories with strict referential integrity.

### Key Capabilities
- **Organizational Structure**: Department hierarchies, cost centers, and granular descriptions.
- **Role & Compensation Bands**: Levels, salary ranges (min/mid/max bands), overtime eligibility, and grade systems.
- **Comprehensive Employee Records**: Demographics, reporting structures (manager-subordinate graphs), statutory flags (PF, ESI), and exit tracking.
- **Effective-Dated Assignments**: Temporal role and departmental movement logging for auditing transfers and promotions.
- **Production-Ready Core**: Async-capable FastAPI runtime, SQLAlchemy 2.0 ORM, Pydantic V2 schemas, and full Pytest coverage.

---

## 🏗️ Architecture & Core Models

```mermaid
erDiagram
    Department ||--o{ Role : "defines"
    Department ||--o{ Employee : "employs"
    Department ||--o{ EmployeeAssignment : "tracks"
    Role ||--o{ Employee : "assigned_to"
    Role ||--o{ EmployeeAssignment : "historical_role"
    Employee ||--o{ Employee : "manages"
    Employee ||--o{ EmployeeAssignment : "assignment_history"
```

| Model | Table | Description |
|---|---|---|
| `Department` | `departments` | Organizational units and financial cost centers (`CC-001`, etc.) |
| `Role` | `roles` | Job titles, grade hierarchy, and annual compensation bands |
| `Employee` | `employees` | Core worker profiles, statutory statuses, manager relationships |
| `EmployeeAssignment` | `employee_assignments` | Effective-dated tracking of department/role transitions |
| `SalaryStructure` | `salary_structures` | Compensation bands, breakdown allowances, and revisions history |
| `Holiday` | `holidays` | Company holidays calendar with weekend/national day flags |
| `LeaveType` | `leave_types` | Leave quota policies (CL, SL, EL, ML, BL, LOP) |
| `LeaveBalance` | `leave_balances` | Employee leave ledger (allocated, used, remaining days) |
| `LeaveRequest` | `leave_requests` | Leave applications state machine (`APPLIED` -> `APPROVED`/`REJECTED`) |
| `Attendance` | `attendance` | Daily check-in/out records, WFH, overtime, and missing checkouts |

---

## 🚀 Quickstart Guide: Run This Project in 10 Steps

Follow these 10 steps to clone, configure, run, and test LedgerForge locally:

### Step 1: Clone the Repository
```powershell
git clone https://github.com/abhinav2231/ledgerforge.git
```

### Step 2: Navigate into the Project
```powershell
cd ledgerforge
```

### Step 3: Create a Virtual Environment
```powershell
python -m venv .venv
```

### Step 4: Activate the Virtual Environment
```powershell
.venv\Scripts\activate
```

### Step 5: Install Dependencies
```powershell
pip install -r requirements.txt
```

### Step 6: Configure Environment Variables
```powershell
copy .env.example .env
```
*(Default configuration uses SQLite at `./ledgerforge.db` out of the box).*

### Step 7: Apply Database Migrations
```powershell
alembic upgrade head
```

### Step 8: Seed Initial Database Records
```powershell
python -m scripts.seed_example
```
*(Seeds the initial 11 departments into the database).*

### Step 9: Start the Development Server
```powershell
uvicorn app.main:app --reload
```
The API server will start at `http://127.0.0.1:8000`.

### Step 10: Run the Test Suite
```powershell
pytest -v
```

---

## 📡 API Endpoints & Interactive Docs

Once running, explore the interactive Swagger documentation at:
👉 **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)**

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Redirects automatically to `/docs` |
| `GET` | `/health` | Health check endpoint returning service status |
| `GET` | `/departments` | List all registered departments with metadata |
| `GET` | `/departments/{id}` | Get detail of a specific department by ID |
| `GET` | `/employees` | List employees with pagination, search, & department filter |
| `GET` | `/employees/{employee_id}` | Retrieve profile for a single employee |
| `POST` | `/employees` | Create a new employee record |
| `PATCH` | `/employees/{employee_id}` | Partially update an existing employee record |
| `DELETE` | `/employees/{employee_id}` | Soft delete employee (sets exit_date & status = Exited) |
| `GET` | `/employees/{employee_id}/team` | Get manager profile and their direct reports |
| `GET` | `/employees/{employee_id}/salaries` | View complete salary history |
| `GET` | `/employees/{employee_id}/salaries/as-of` | Exact salary active on target date (e.g. March pay after June raise) |
| `POST` | `/salaries` | Add a new salary structure revision (auto-closes prior open tier) |
| `GET` | `/attendance/{employee_id}/summary` | Monthly attendance breakdown (present, wfh, absent, late, lop, OT) |
| `POST` | `/leaves` | Apply for leave; auto-computes working days excluding weekends & holidays |
| `POST` | `/leaves/{request_id}/approve` | Approve leave request & deduct days from leave balance (400 if insufficient) |
| `POST` | `/leaves/{request_id}/reject` | Reject leave request without touching balance |
| `GET` | `/leaves/{request_id}` | Retrieve leave request details and decision state |
| `GET` | `/employees/{employee_id}/leave-balance` | Fetch employee leave balance ledger |

### Sample Department API Response
![Swagger UI Response](docs/swagger_departments_response.png)

---

## ⏱️ Attendance & Biometric Data Rules

### Deterministic MISSING_CHECKOUT Rule
Real-world biometric punch and card-swipe terminals frequently experience punch anomalies where an employee checks in at the start of their shift (e.g., 09:00 AM) but forgets to check out, or encounters a device network failure upon egress. In LedgerForge OS, attendance rows marked with `data_quality_flag == "MISSING_CHECKOUT"` are deterministically credited as a full **1.0 Present Day** (preserving their check-in status, e.g., PRESENT or WFH), guaranteeing employees are not unfairly penalized with Loss of Pay (LOP) deductions for biometric hardware failures. However, to maintain strict fiscal governance, unverified overtime is disallowed (`overtime_hours` is evaluated at `0.0`). The incident is logged in `missing_checkout_count` to provide HR operations with an auditable compliance trail for manual manager regularization.

### Half-Day Leave Design Sketch & Architectural Extension
To cleanly support half-day leaves (morning vs. afternoon sessions) across leave accounting and payroll runs:
- **Session Modeling**: Extend `LeaveRequest` with a `session: Enum('FULL_DAY', 'FIRST_HALF', 'SECOND_HALF')` field and a `unit: Float` defaulting to `1.0` (or `0.5` for session requests).
- **Working-Day Computation**: When `unit == 0.5`, `calculate_working_days()` yields `0.5` days for single-date requests (skipping weekends and holidays). If an employee applies for morning leave and punches in for afternoon work, `Attendance.status` is registered as `HALF_DAY_PAID` or `HALF_DAY_UNPAID` with `hours_worked = 4.5`.
- **Balance & Payroll Integration**: Approved half-day leaves deduct exactly `0.5` from `LeaveBalance.remaining`. During payroll runs, each `HALF_DAY_UNPAID` row contributes `0.5` towards `lop_days` (Loss of Pay), calculating payable days as `calendar_days - lop_days` with exact fractional-day precision.

---

## 📦 Project Structure

```plaintext
ledgerforge/
├── alembic/                  # Database migration scripts & environment
│   ├── versions/             # Auto-generated schema migration versions
│   └── env.py                # Migration runtime configuration
├── app/
│   ├── __init__.py
│   ├── config.py             # Pydantic BaseSettings & env resolution
│   ├── database.py           # Engine & SessionLocal setup
│   ├── main.py               # FastAPI application entrypoint & lifecycle
│   ├── models.py             # SQLAlchemy 2.0 ORM domain models
│   ├── schemas.py            # Pydantic V2 schemas & serialization models
│   ├── services/
│   │   ├── __init__.py
│   │   └── salary_service.py # Salary service business logic & active dates
│   └── routers/
│       ├── __init__.py
│       ├── departments.py    # Department REST endpoints
│       ├── employees.py      # Employee & team REST endpoints
│       └── salaries.py       # Salary structures & history REST endpoints
├── docs/
│   ├── er_diagram.md         # Mermaid ER diagram & domain model documentation
│   └── swagger_departments_response.png
├── scripts/
│   ├── __init__.py
│   ├── seed_example.py       # Idempotent DB seeder for initial setup
│   └── seed_loader.py        # Seed loader importing CSV datasets
├── tests/
│   ├── __init__.py
│   ├── test_departments.py   # Pytest suite for departments & system health
│   ├── test_employees.py     # Pytest suite for employees CRUD & team
│   └── test_seed_loader.py   # Pytest suite verifying dataset counts & idempotency
├── alembic.ini               # Alembic configuration
├── docker-compose.dev.yml    # Optional local PostgreSQL container
├── pyproject.toml            # Project tool configurations & Pytest settings
├── requirements.txt          # Python dependencies
└── README.md
```

---

## 🐘 Optional: Local PostgreSQL with Docker

To run with PostgreSQL instead of SQLite:

1. Start the PostgreSQL container:
   ```bash
   docker compose -f docker-compose.dev.yml up -d
   ```
2. Update `.env`:
   ```ini
   DATABASE_URL=postgresql+psycopg2://ledger:ledger@localhost:5432/ledgerforge
   ```
3. Run the database seeder:
   ```bash
   python -m scripts.seed_example
   ```