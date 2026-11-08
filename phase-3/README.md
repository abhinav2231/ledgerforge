# Aura Workforce OS (LedgerForge)

> High-performance, clean-architecture backend engine for modern workforce management, statutory payroll processing, double-entry general ledger accounting, customer billing, and vendor expense controls.

---

## 🌟 Overview

**Aura Workforce OS (LedgerForge)** is an enterprise-grade ERP and workforce operations platform. Built with Python, FastAPI, SQLAlchemy 2.0, and Pydantic v2, it integrates human resource management, automated Indian statutory compliance, double-entry financial accounting, customer billing, and procurement spend management into a single, cohesive, audit-compliant system.

### Key Capabilities

- **Organization & Role Hierarchies**: Department cost centers, multi-level reporting structures, job grades, and compensation bands.
- **Employee Lifecycle Management**: Onboarding, profile management, manager-subordinate relationship graphs, statutory attributes, and history-preserving soft deletes.
- **Effective-Dated Salary History**: Temporal compensation revisions with automatic boundary management for historical pay queries.
- **Attendance & Leave Accounting**: Biometric check-in/out tracking, automated handling for punch anomalies (`MISSING_CHECKOUT`), working-day calculations excluding weekends/holidays, and leave balance ledger.
- **Statutory Indian Payroll Engine**: Pure mathematical engine calculating gross-to-net pay using exact decimal precision (`Decimal` and `ROUND_HALF_UP`), Section 87A rebate with marginal relief, PF wage ceilings (INR 15,000), ESI thresholds (INR 21,000), Professional Tax, and Loss of Pay (LOP) calendar-day pro-ration.
- **Digital Payslips & Indian Number Formatting**: Dynamic JSON and pure-Python zero-dependency PDF 1.4 generator featuring Indian currency formatting (`1,23,456.00`) and role-based access control.
- **Double-Entry General Ledger**: Enforces the accounting golden rule (`Total Debits == Total Credits`), immutable posted entries, point-in-time balance calculations, audit-ready reversal workflows, and payroll accrual journal lines.
- **Customer Billing & Receivables Reconciliation**: Invoice lifecycle management (`DRAFT` → `SENT` → `PAID` / `CANCELLED`), 18% GST output tax handling, receipt recording, and 100% reconciliation between Accounts Receivable (Account 1100) and open customer invoices.
- **Vendor Spend Management & Approval Controls**: Full 3-stage expense bill lifecycle (`SUBMITTED` → `APPROVED` → `PAID`), separation of duties enforcement (bill creator cannot approve their own bill), duplicate bill detection (exact reference or same vendor + date + amount), and double-entry accounts payable accounting without double-counting expenses.
- **Authentication & Role-Based Access Control (RBAC)**: Secure user management using salted bcrypt password hashing, 30-minute stateless HMAC-SHA256 JWT tokens, granular role permissions (`ADMIN`, `HR`, `EMPLOYEE`), employee self-only payslip isolation, and immediate token invalidation on account deactivation.
- **Configurable Tax Rules & Statutory Reporting**: Database-driven tax brackets, parameters (standard deduction, Section 87A rebate, cess), and statutory rates (PF, ESI, PT), admin-only rule modification via API, dynamic recalculation on reruns preserving historical payroll immutability, and 100% reconciling monthly PF, ESI, and TDS compliance reports.
- **Core Financial Statements & Balance Sheet Equation**: Trial Balance, Profit & Loss, and Balance Sheet strictly filtering active leaf accounts (`is_group == 'N'`), verifying the fundamental equation ($\text{Assets} = \text{Liabilities} + \text{Equity} + \text{Current Profit}$) to 0.00 paisa, with zero mismatches against Validation Vault summary and trial-balance.

---

## 🏗️ Architecture & Domain Models

```mermaid
erDiagram
    Department ||--o{ Role : "defines"
    Department ||--o{ Employee : "employs"
    Department ||--o{ EmployeeAssignment : "tracks"
    Role ||--o{ Employee : "assigned_to"
    Role ||--o{ EmployeeAssignment : "historical_role"
    Employee ||--o{ Employee : "manages"
    Employee ||--o{ EmployeeAssignment : "assignment_history"
    Employee ||--o{ SalaryStructure : "compensation_history"
    Employee ||--o{ Attendance : "attendance_logs"
    Employee ||--o{ LeaveRequest : "leave_applications"
    Employee ||--o{ LeaveBalance : "leave_entitlements"
    LeaveType ||--o{ LeaveRequest : "categorizes"
    LeaveType ||--o{ LeaveBalance : "allocates"
    JournalEntry ||--o{ JournalLine : "contains"
    ChartOfAccount ||--o{ JournalLine : "categorizes"
    Client ||--o{ Invoice : "billed_to"
    Invoice ||--o{ InvoiceItem : "contains"
    Invoice ||--o{ InvoicePayment : "settled_by"
    Vendor ||--o{ Expense : "submits"
```

### Core Domain Models

| Domain | Model | Table | Description |
|---|---|---|---|
| **Organization** | `Department` | `departments` | Organizational units and financial cost centers (`CC-001`, etc.) |
| | `Role` | `roles` | Job titles, grade hierarchy, and annual compensation bands |
| **Workforce** | `Employee` | `employees` | Core worker profiles, statutory flags (PF/ESI), manager self-reference |
| | `EmployeeAssignment`| `employee_assignments` | Effective-dated tracking of department and role transitions |
| **Compensation** | `SalaryStructure` | `salary_structures` | Compensation breakdown (Basic, HRA, DA, Special Allowance) & history |
| **Attendance & Leave** | `Holiday` | `holidays` | Company holiday calendar with date and holiday type |
| | `LeaveType` | `leave_types` | Leave quota policies (CL, SL, EL, ML, BL, LOP) |
| | `LeaveBalance` | `leave_balances` | Employee leave ledger (allocated, used, pending days) |
| | `LeaveRequest` | `leave_requests` | Leave workflow states (`APPLIED` → `APPROVED` / `REJECTED`) |
| | `Attendance` | `attendance` | Daily check-in/out records, WFH, overtime, and missing checkouts |
| **General Ledger** | `ChartOfAccount` | `chart_of_accounts` | Standard accounting codes (Assets, Liabilities, Equity, Revenue, Expense) |
| | `JournalEntry` | `journal_entries` | Balanced double-entry transaction headers with posting period & status |
| | `JournalLine` | `journal_lines` | Individual debit and credit line items mapped to accounts and cost centers |
| **Billing & AR** | `Client` | `clients` | Customer master data, GST registration, payment terms, and contacts |
| | `Invoice` | `invoices` | Customer invoices with subtotal, GST output, amount paid, and balance due |
| | `InvoiceItem` | `invoice_items` | Itemized invoice lines with quantity, unit price, and revenue account |
| | `InvoicePayment` | `invoice_payments` | Customer payment receipts linked to invoices and ledger entries |
| **Procurement & AP** | `Vendor` | `vendors` | Vendor master profiles, primary expense account, and payment terms |
| | `Expense` | `expenses` | Vendor bills tracking lifecycle (`SUBMITTED`, `APPROVED`, `PAID`) |
| **Payroll Runs & Postings** | `PayrollRun` | `payroll_runs` | Payroll run headers tracking status (`DRAFT`, `PROCESSED`, `APPROVED`, `PAID`, `REVERSED`), idempotency key, & totals |
| | `PayrollItem` | `payroll_items` | Itemized monthly payslip calculations per employee with cost & deduction breakdown |
| **Authentication & RBAC** | `User` | `users` | User credentials, bcrypt password hash, roles (ADMIN, HR, EMPLOYEE), and active status |
| **Tax & Statutory Config** | `TaxSlab` | `tax_slabs` | Progressive income tax slabs by financial year and regime (slabs 0..4L, 4..8L, etc.) |
| | `TaxParameter` | `tax_parameters` | Configurable tax parameters (standard deduction, Section 87A rebate limit, cess) |
| | `StatutoryRate` | `statutory_rates` | Statutory deduction percentages, wage ceilings, and fixed amounts (PF, ESI, PT) |

---

## 📦 Project Directory Structure

```plaintext
ledgerforge/
├── alembic/                          # Database schema migration environment
│   ├── versions/                     # Versioned migration revision scripts
│   └── env.py                        # Migration runtime configuration
├── app/
│   ├── __init__.py
│   ├── config.py                     # Pydantic BaseSettings & environment loader
│   ├── database.py                   # SQLAlchemy engine, session maker, & Base
│   ├── main.py                       # FastAPI application entrypoint & router aggregation
│   ├── models.py                     # Declarative SQLAlchemy ORM domain models
│   ├── schemas.py                    # Pydantic validation schemas & request/response DTOs
│   ├── seed.py                       # Helper script triggering dataset seed loader
│   ├── routers/                      # Modular API route controllers
│   │   ├── __init__.py
│   │   ├── attendance.py             # Attendance summaries & leave management endpoints
│   │   ├── auth.py                   # JWT authentication, login, profile, & user deactivation
│   │   ├── departments.py            # Department master data & cost center routes
│   │   ├── employees.py              # Employee CRUD, search, pagination, & org tree
│   │   ├── expenses.py               # Vendors, bill submission, approvals, & spend reports
│   │   ├── invoices.py               # Clients, invoices, payment receipts, & receivables
│   │   ├── ledger.py                 # Chart of accounts, journal entries, & balances
│   │   ├── payroll_runs.py           # Payroll run lifecycle, idempotency, & Check 2 audit
│   │   ├── payslips.py               # Employee payslip JSON and printable PDF endpoints
│   │   ├── salaries.py               # Salary revisions & point-in-time wage history
│   │   ├── tax_statutory.py          # Configurable tax slabs (Admin-only) & statutory reports
│   │   └── financial_reports.py      # Trial Balance, Profit & Loss, and Balance Sheet endpoints
│   └── services/                     # Business logic and calculation engines
│       ├── __init__.py
│       ├── attendance_service.py     # Attendance aggregation & working-day computation
│       ├── auth_service.py           # Password hashing, JWT token issuance, & RBAC enforcement
│       ├── expense_service.py        # Vendor bill approvals, duplicate detection, & spend audit
│       ├── financial_reports_service.py # Core financial statements generator & CSV exporter
│       ├── invoice_service.py        # Invoice lifecycle, GST calculation, & AR reconciliation
│       ├── ledger_service.py         # Double-entry ledger validation, postings, & balance queries
│       ├── payroll_engine.py         # Pure mathematical statutory payroll calculation engine
│       ├── payroll_run_service.py    # Payroll run state flow, ledger posting, & Check 2 reconciliation
│       ├── payslip_service.py        # Indian number formatting & pure-Python PDF generator
│       ├── salary_service.py         # Salary history management & revision chaining
│       └── tax_statutory_service.py  # Dynamic tax calculation & monthly PF/ESI/TDS report generator
├── docs/                             # Architecture diagrams, specifications, & audit logs
│   ├── day10_receivables_list.txt    # Accounts Receivable reconciliation report
│   ├── day11_monthly_expense_comparison.txt # Monthly vendor spend audit vs reference data
│   ├── day12_check2_reconciliation.txt # Check 2 monthly payroll vs ledger reconciliation report
│   ├── day13_role_permission_matrix.txt # Role-based access control route permission matrix
│   ├── day14_tax_and_statutory_reports.txt # Before/After tax slab changes & statutory compliance audit
│   ├── day15_three_financial_reports.txt # Trial Balance, P&L, Balance Sheet, & Departmental Analysis
│   ├── day9_sample_journal_entry_table.txt # Formatted double-entry payroll posting table
│   ├── er_diagram.md                 # Entity-Relationship diagram & schema documentation
│   ├── monthly_expense_comparison.txt# Reference monthly spend table
│   ├── payroll_rules.md              # Plain-English statutory calculation documentation
│   ├── receivables_list.txt          # Exported client receivables aging report
│   ├── role_permission_matrix.txt    # Formatted route permission matrix
│   ├── sample_journal_entry_table.txt # Reference journal entry format
│   └── sample_payslip_*.pdf          # Sample generated payslips in PDF format
├── scripts/                          # Administrative, batch, and verification tools
│   ├── __init__.py
│   ├── generate_terminal_screenshots.py # Visual evidence generator
│   ├── run_payroll_verification.py   # Batch runner validating 7,340 payroll calculations
│   ├── seed_example.py               # Minimal seeder for quickstart environments
│   ├── seed_loader.py                # Full transactional CSV seed loader for all tables
│   └── verify_hand_check.py          # Attendance and leave reconciliation checker
├── tests/                            # Comprehensive Pytest test suite (69 tests)
│   ├── __init__.py
│   ├── test_attendance.py            # Attendance summaries, working days, & leave approvals
│   ├── test_auth_security.py         # Logins, bcrypt hashing, JWT expiry, & RBAC enforcement
│   ├── test_departments.py           # Department endpoints & schema index integrity
│   ├── test_employees.py             # Employee CRUD, search, pagination, & soft delete
│   ├── test_expenses.py              # Vendor bills, separation of duties, & duplicate check
│   ├── test_financial_reports.py     # Trial Balance, P&L, Balance Sheet, & Vault reconciliation
│   ├── test_invoices.py              # Invoicing, GST, payments, and Check 3 AR reconciliation
│   ├── test_ledger.py                # Balanced journal entries, immutability, & payroll posting
│   ├── test_payroll.py               # Precision math, statutory tax slabs, PF, ESI, PT, & LOP
│   ├── test_payroll_runs.py          # Run lifecycle, idempotency, atomic rollback, & Check 2
│   ├── test_payslips.py              # Indian number formatting, access control, & PDF output
│   ├── test_salaries.py              # Salary structure timeline & historical pay lookups
│   ├── test_seed_loader.py           # Seed loader idempotency & row count verification
│   └── test_tax_statutory.py         # Dynamic tax rules, admin slab edits, & statutory reports
├── alembic.ini                       # Alembic CLI configuration
├── docker-compose.dev.yml            # Local PostgreSQL development container
├── pyproject.toml                    # Pytest configuration & compiler flags
├── requirements.txt                  # Python runtime package dependencies
└── README.md                         # Project documentation
```

---

## 🚀 Quickstart Guide

Follow these steps to set up, seed, run, and test Aura Workforce OS (LedgerForge) locally:

### 1. Clone the Repository
```powershell
git clone https://github.com/abhinav2231/ledgerforge.git
cd ledgerforge
```

### 2. Create and Activate a Virtual Environment
```powershell
python -m venv .venv
.venv\Scripts\activate
# Or in PowerShell:
# .\.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Configure Environment Variables
```powershell
copy .env.example .env
```
*(Default settings use local SQLite at `./ledgerforge.db`).*

### 5. Apply Database Migrations
```powershell
python -m alembic upgrade head
```

### 6. Populate Complete Dataset
To seed all organization, employee, attendance, financial ledger, invoice, and vendor bill records:
```powershell
python scripts/seed_loader.py
```

### 7. Start the Development Server
```powershell
python -m uvicorn app.main:app --reload
```
The server will start at `http://127.0.0.1:8000`.

### 8. Run the Test Suite
```powershell
python -m pytest -v
```

---

## 📡 API Endpoints Reference

Interactive OpenAPI documentation is available at:
👉 **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)**

### Authentication & Access Control
| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/auth/login` | Authenticate user credentials and return 30-minute signed JWT token |
| `GET` | `/auth/me` | Fetch active profile of currently authenticated user |
| `GET` | `/auth/role-matrix` | Return full Route Permission Matrix showing allowed roles per endpoint |
| `POST` | `/auth/users/{id}/deactivate` | Admin-only endpoint to deactivate a user account immediately |
| `POST` | `/auth/users/{id}/activate` | Admin-only endpoint to re-activate a user account |

### Organization & Employees
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check endpoint returning service status |
| `GET` | `/departments` | List all registered departments with cost centers |
| `GET` | `/departments/{id}` | Get details of a specific department |
| `GET` | `/employees` | List employees with pagination, search, & department filtering |
| `GET` | `/employees/{id}` | Retrieve employee profile |
| `POST` | `/employees` | Register a new employee record |
| `PATCH` | `/employees/{id}` | Partially update employee profile |
| `DELETE` | `/employees/{id}` | Soft delete employee (sets `exit_date` and status to `Exited`) |
| `GET` | `/employees/{id}/team` | Retrieve employee reporting structure and direct reports |

### Compensation & History
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/employees/{id}/salaries` | Retrieve complete chronological salary revision history |
| `GET` | `/employees/{id}/salaries/as-of` | Retrieve active salary structure on a target date |
| `POST` | `/salaries` | Record a salary revision (automatically closes previous open band) |

### Attendance & Leaves
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/attendance/{id}/summary` | Monthly attendance breakdown (present, wfh, absent, late, LOP, OT) |
| `POST` | `/leaves` | Submit leave request (auto-computes working days excluding holidays) |
| `GET` | `/leaves/{request_id}` | Retrieve leave request details and approval status |
| `POST` | `/leaves/{request_id}/approve` | Approve leave request and deduct days from balance |
| `POST` | `/leaves/{request_id}/reject` | Reject leave request without modifying leave balance |
| `GET` | `/employees/{id}/leave-balance` | Fetch employee leave balance ledger |

### Payslips & Statutory Compensation
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/payslips/{employee_id}/{run_id}` | Calculate and retrieve employee payslip (JSON format) |
| `GET` | `/payslips/{employee_id}/{run_id}?format=pdf` | Download formatted payslip as a printable PDF 1.4 document |
| `GET` | `/payslips/{employee_id}/{run_id}/pdf` | Direct PDF download route with role-based access control |

### Double-Entry General Ledger
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/ledger/accounts` | List complete Chart of Accounts hierarchy |
| `GET` | `/ledger/accounts/{code}/balance` | Query point-in-time account balance respecting normal balance rules |
| `POST` | `/ledger/entries` | Post a new balanced journal entry (`Total Debits == Total Credits`) |
| `PATCH`| `/ledger/entries/{entry_id}` | Enforces immutability: returns 400 Bad Request on modification attempts |
| `POST` | `/ledger/entries/{entry_id}/reverse` | Post a balanced reversing entry for audit-compliant adjustments |
| `POST` | `/ledger/payroll-postings/{run_id}` | Generate balanced payroll accrual journal lines for accounts 5001..5005 |

### Customer Invoicing & Receivables
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/clients` | List all registered clients with payment terms and contact details |
| `GET` | `/invoices` | List invoices filtered by client and status (`DRAFT`, `SENT`, `PAID`, etc.) |
| `POST` | `/invoices` | Create a customer invoice (`DRAFT` status creates zero ledger entries) |
| `POST` | `/invoices/{id}/send` | Issue invoice: transitions to `SENT` and posts to Account 1100, Revenue, & GST |
| `POST` | `/invoices/{id}/payments` | Record customer receipt: credits Account 1100 and debits Bank Account 1001 |
| `POST` | `/invoices/{id}/cancel` | Cancel invoice: automatically posts reversing journal entry if sent |
| `GET` | `/receivables` | Accounts Receivable report reconciled against Account 1100 balance |

### Vendors & Expense Bills
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/vendors` | List registered vendors with payment terms and primary expense accounts |
| `GET` | `/expenses` | List expense bills filtered by status (`SUBMITTED`, `APPROVED`, `PAID`) & vendor |
| `POST` | `/expenses` | Submit a vendor bill (checks duplicates; `SUBMITTED` creates zero ledger entries) |
| `POST` | `/expenses/{id}/approve` | Approve bill (enforces separation of duties; debits 51xx & GST, credits AP 2001) |
| `POST` | `/expenses/{id}/pay` | Settle bill (debits AP 2001, credits Bank 1001/1002; expense is never doubled) |
| `GET` | `/expenses/spend-report` | Monthly and vendor spend analysis reconciled against official data |

### Payroll Runs & Ledger Bridge
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/payroll-runs` | List all historical and active payroll runs with status and financial totals |
| `GET` | `/payroll-runs/{id}` | Detailed financial summary of a single payroll run |
| `GET` | `/payroll-runs/{id}/items` | Paginated itemized employee payslip records for the run |
| `POST` | `/payroll-runs` | Initialize a new `DRAFT` payroll run with a unique idempotency key |
| `POST` | `/payroll-runs/{id}/process` | Process employee calculations and aggregate gross, deductions, and employer costs |
| `POST` | `/payroll-runs/{id}/approve` | Approve run & post balanced accrual entry to ledger (protected by idempotency) |
| `POST` | `/payroll-runs/{id}/pay` | Settle run: transitions status to `PAID` and records pay date |
| `POST` | `/payroll-runs/{id}/reverse` | Reverse posted payroll run by generating an offsetting balanced reversal entry |
| `GET` | `/payroll-runs/reconciliation/check-2` | Run Check 2 reconciliation auditing 18/18 months against ledger accounts 5001..5005 |

### Configurable Tax Rules & Statutory Reports
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/tax-config` | List configurable tax slabs, tax parameters, and statutory rates from database tables |
| `PATCH` | `/tax-config/slabs/{id}` | Admin-only endpoint to modify tax slab rates or thresholds |
| `GET` | `/tax-config/rerun/{emp_id}/{run_id}` | Dynamically rerun employee monthly tax using active DB slabs without altering past records |
| `GET` | `/reports/statutory/{report_type}` | Generate monthly PF, ESI, or TDS statutory compliance schedules reconciling with payroll |

### Core Financial Statements (Month-End Close)
| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/reports/trial-balance` | Generate Trial Balance across leaf accounts (`is_group == 'N'`); export CSV |
| `GET` | `/reports/profit-and-loss` | Generate P&L (Gross Revenue, Total Operating Expenses, Net Profit) |
| `GET` | `/reports/balance-sheet` | Generate Balance Sheet verifying Assets = Liabilities + Equity + Current Profit |
| `GET` | `/reports/statements-summary` | Retrieve complete executive formatted financial statements summary text |

---

## ⚖️ Financial & Statutory Compliance Rules

### Double-Entry Accounting Golden Rule
Every journal entry posted to the ledger is strictly required to satisfy:
$$\sum \text{Debits} = \sum \text{Credits}$$
Any entry where debits do not equal credits, or where negative amounts are submitted, is rejected with a descriptive `ValueError`. Once posted, entries are immutable: modifications are prohibited, and adjustments must be recorded through balanced reversal entries (`source_type = 'REVERSAL'`).

### Invoicing & Accounts Receivable Reconciliation (Check 3)
Customer invoices integrate directly with the general ledger:
1. **Draft Isolation**: Invoices in `DRAFT` status have no effect on the financial statements.
2. **Invoice Issuance (`send_invoice`)**:
   - **Debit 1100 (Accounts Receivable)**: Total invoice amount (inclusive of GST).
   - **Credit 4xxx (Service Revenue)**: Base service amount.
   - **Credit 2200 (GST Output Payable)**: 18% GST component.
3. **Receipt Processing (`record_invoice_payment`)**:
   - **Debit 1001 (Bank - Operating Account)**: Payment received.
   - **Credit 1100 (Accounts Receivable)**: Payment amount.
4. **Reconciliation**: Total open invoices (`SENT`, `OVERDUE`, `PARTIALLY_PAID`) reconcile with Account 1100 balance with zero discrepancy (`diff == 0.00`).

### Vendor Expense Bills & Accounts Payable Cycle
Vendor expenses mirror incoming revenue while enforcing internal controls:
1. **3-Stage Lifecycle (`SUBMITTED` → `APPROVED` → `PAID`)**:
   - **SUBMITTED**: Staff submits vendor bills. Generates zero journal entries and cannot be paid.
   - **APPROVED**: Department head or finance approves the bill. Recognizes the expense and creates the payable:
     - **Debit 51xx (Expense Account)**: Net amount excluding GST (tagged with cost center).
     - **Debit 1200 (GST Input Credit)**: Claimable GST amount.
     - **Credit 2001 (Accounts Payable)**: Gross liability amount.
   - **PAID**: Settlement clears the liability without double-counting the expense:
     - **Debit 2001 (Accounts Payable)**: Clears payable to 0.00.
     - **Credit 1001 (Bank - Operating Account)** / **1002 (Petty Cash)**: Funds disbursed.
2. **Separation of Duties**: Bill submitters (`submitted_by`) are strictly forbidden from approving their own bills (`approved_by`), returning a `400 Bad Request` upon violation.
3. **Duplicate Detection**: Flags potential duplicates based on exact `bill_reference` or matching `vendor_id + expense_date + total_amount`.

### Indian Statutory Payroll Engine
- **Calendar-Day Pro-ration**: Fixed monthly pay components (Basic, HRA, Conveyance, Medical, Special Allowance) are pro-rated based on payable days:
  $$\text{Payable Days} = \text{Days Employed} - \text{Loss of Pay (LOP) Days}$$
- **Overtime Pay**: Eligible non-exempt roles earn 2x hourly rate (calculated across 208 monthly hours), capped at 50 hours per month.
- **Provident Fund (PF)**: 12% calculated on earned Basic, capped at the statutory wage ceiling of INR 15,000.
- **Employee State Insurance (ESI)**: 0.75% employee contribution and 3.25% employer contribution for employees earning fixed gross pay $\le$ INR 21,000.
- **Professional Tax (PT)**: INR 200 per month for gross earnings $\ge$ INR 25,000.
- **New Tax Regime TDS**: Annualized taxable income computation factoring in the INR 75,000 standard deduction, Section 87A tax rebate for taxable income up to INR 12,00,000 with marginal relief, and 4% Health & Education cess.

### Payroll Runs, Ledger Bridge & Check 2 Reconciliation
The payroll run engine bridges statutory employee compensation to the double-entry general ledger:
1. **4-Stage State Machine (`DRAFT` → `PROCESSED` → `APPROVED` → `PAID` / `REVERSED`)**:
   - **`DRAFT`**: Creates the run header with a unique idempotency key (`payroll:YYYY-MM:ZNT`). All financial totals start at `0.00`.
   - **`PROCESSED`**: Computes or aggregates employee payroll items, updating `total_gross`, `total_deductions`, `total_net`, `total_employer_contributions`, `total_employer_cost`, and `employees_paid`. Ledger entries are not yet posted.
   - **`APPROVED`**: Posts the balanced double-entry accrual entry:
     - **Debits (Accounts 5001–5005 by Department)**: 5001 (Salaries & Wages), 5002 (Overtime Expense), 5003 (Incentives & Bonus), 5004 (Employer PF), and 5005 (Employer ESI). The sum of 5001–5005 equals `total_employer_cost`.
     - **Credits (Company Liabilities & Recoveries)**: 2100 (Net Salaries Payable), 2110 (PF Payable), 2120 (ESI Payable), 2130 (TDS Payable), 2140 (Professional Tax Payable), and 1300 (Employee Advance / Loan Recovery).
     - Updates `status = "APPROVED"` and stores the generated `journal_entry_id`.
   - **`PAID`**: Records disbursement date and marks the run `PAID`.
   - **`REVERSED`**: Generates a balanced offsetting reversing entry (`source_type = 'PAYROLL_RUN_REVERSAL'`) and transitions the run to `REVERSED`.
2. **Idempotency Protection**: Double-clicking "Approve" checks if `pr.journal_entry_id` exists or if a `POSTED` entry exists with `source_type="PAYROLL_RUN"` and `source_id=run_id`. If found, it immediately returns the existing entry with `idempotent_replay: true` without duplicating rows.
3. **Atomic Rollback**: Ledger posting and run status updating occur within an atomic database transaction. Any failure triggers a complete `db.rollback()`.
4. **Check 2 Reconciliation**: Confirms that for all 18 historical months (`PR-2025-04` through `PR-2026-09`), `payroll_runs.total_employer_cost` matches net debits on accounts 5001..5005 to the exact paisa (0.00 discrepancy). Runs audit passes 18/18 months.

### Authentication, Cryptographic Hashing & Role-Based Access Control (RBAC)
User security and route isolation adhere to strict enterprise access control standards:
1. **Cryptographic Password Hashing**: Plaintext passwords are never stored. Passwords are salted and hashed using bcrypt (`$2b$...`) or salted PBKDF2-HMAC-SHA256.
2. **30-Minute JWT Token Lifecycle**: On successful login (`POST /auth/login`), users receive an HMAC-SHA256 JWT signed with an environment-loaded `SECRET_KEY`, encoding user ID (`sub`), username, role (`ADMIN`, `HR`, `EMPLOYEE`), employee reference, and an exact 30-minute expiration window (`exp`).
3. **Authentication (401) vs. Authorization (403)**:
   - **401 Unauthorized**: Missing/invalid bearer token, tampered signature, expired session, or deactivated account.
   - **403 Forbidden**: Authenticated token present, but user role lacks sufficient permission for the requested action (e.g. employee attempting to list all employees or approve payroll).
4. **Immediate Token Revocation on User Deactivation**: The `get_current_user_from_token` dependency verifies the user's live status in the database on every authenticated request. An admin deactivating an employee (`POST /auth/users/{id}/deactivate`) immediately invalidates all active tokens held by that user, returning `401 Unauthorized`.
5. **Employee Self-Only Payslip Isolation**: Employees can only retrieve their own payslip (`/payslips/{employee_id}/{run_id}`). Requesting another employee's payslip is denied with `403 Forbidden`.

### Configurable Tax Law, Statutory Schedulers & Multi-Regime Design
1. **Configuration as Data**: Statutory parameters are entirely decoupled from Python code. Tax brackets (`tax_slabs`), general parameters (`tax_parameters`: standard deduction INR 75,000, Section 87A rebate limit INR 7,00,000, 4% cess), and statutory limits (`statutory_rates`: PF 12% capped at INR 15,000 basic, ESI 0.75%/3.25% up to INR 21,000 gross, Professional Tax INR 200) reside in database tables.
2. **Dynamic Annual Tax Computation**:
   $$\text{Annual Gross Projection} = (\text{Monthly Fixed Gross} \times 12) + \text{Extra Pay}$$
   $$\text{Annual Taxable Base} = \max(0, (\text{Monthly Fixed Gross} \times 12) - \text{Standard Deduction})$$
   Base monthly tax is pro-rated on calendar days, and marginal tax on variable pay / overtime is evaluated dynamically across active tax brackets.
3. **Safe Rule Changes Without Altering Past Months**: Historical payroll records (`payroll_items` from already-posted runs) remain immutable snapshots. Admin modifications via `PATCH /tax-config/slabs/{id}` only affect dynamic calculations or future runs, leaving stored past months untouched.
4. **Statutory Compliance Schedules**: Generates monthly PF, ESI, and TDS compliance reports reconciling 100% with employee payroll items (`MATCH`).
5. **Dual Tax Regime Architecture (Old vs. New Regime)**:
   - *Schema Extension*: `tax_regime` column (`NEW` vs `OLD`) per employee assignment, with tax brackets and parameters filtered by `regime` and `financial_year`.
   - *Investment Declaration Engine*: Support for Chapter VI-A deductions (Section 80C up to ₹1.5L, 80D health insurance, HRA rent exemptions) with mid-year lock rules and quarterly investment proof verification workflows.

### Core Financial Statements & Month-End Close Rules
1. **Never Count Group (Parent) Accounts**:
   - Accounts like 1000 (Assets), 2000 (Liabilities), 3000 (Equity), 4000 (Income), and 5000 (Expenses) have `is_group = 'Y'`.
   - All financial report aggregations strictly filter `ChartOfAccount.is_group == "N"` and `JournalEntry.status == "POSTED"` so group parent headers are never double-counted.
2. **Trial Balance Reconciliation**:
   - Leaf accounts debit and credit sums are computed and net balances evaluated (`debit_balance = max(0, dr - cr)` and `credit_balance = max(0, cr - dr)`).
   - Enforces `Total Debits == Total Credits` and `Total Debit Balances == Total Credit Balances` (difference = 0.00).
   - Reconciles 100% with `verify_ledgerforge.py trial-balance` (40 accounts compared, 0 mismatched).
3. **Profit & Loss Statement (Income Statement)**:
   - Revenue (`INCOME`): Normal credit balance $\rightarrow \text{Net Revenue} = \sum(\text{Credit} - \text{Debit}) = \text{Rs. 1,260,930,052.00}$.
   - Expenses (`EXPENSE`): Normal debit balance $\rightarrow \text{Total Expenses} = \sum(\text{Debit} - \text{Credit}) = \text{Rs. 1,036,246,464.42}$.
   - Net Profit: $\text{Net Revenue} - \text{Total Expenses} = \text{Rs. 224,683,587.58}$ (matches `verify_ledgerforge.py summary`).
4. **Balance Sheet Fundamental Equation**:
   - Assets (`ASSET`): $\sum(\text{Debit} - \text{Credit}) = \text{Rs. 463,762,958.65}$.
   - Liabilities (`LIABILITY`): $\sum(\text{Credit} - \text{Debit}) = \text{Rs. 77,499,607.07}$.
   - Equity (`EQUITY`): $\sum(\text{Credit} - \text{Debit}) = \text{Rs. 161,579,764.00}$.
   - Current Period Profit: $\text{Rs. 224,683,587.58}$.
   - Fundamental Equation:
     $$\text{Assets} = \text{Liabilities} + \text{Equity} + \text{Current Profit}$$
     $$463,762,958.65 = 77,499,607.07 + 161,579,764.00 + 224,683,587.58 \quad (\Delta = 0.00)$$
5. **Departmental Profitability Analysis**:
   - Direct staff costs (5001–5005) and vendor expenses (5101–5301) record `cost_center_department_id`.
   - Customer revenue (4001–4003) is recorded at the client/invoice level without direct delivery department tagging, and shared corporate overheads (D00 Executive Management, D09 IT Infrastructure, HR) require an agreed apportionment key (headcount % or billable hours). True departmental net income requires contract-level department tagging and activity-based costing (ABC) overhead allocation.

---

## 🧪 Testing & Validation Vault Checks

### Running Unit & Integration Tests
Execute the entire test suite covering all 69 tests across 14 modules:
```powershell
pytest -v
```

### Running Official Validation Vault Integrity Checks
To verify the complete dataset against the 5 financial and payroll integrity checks:
```powershell
python -c "import os, shutil, pandas as pd; from app.database import engine; os.makedirs('my_export', exist_ok=True); csv_dir = '../data/csv' if os.path.exists('../data/csv') else 'data/csv'; [shutil.copy(f'{csv_dir}/{f}.csv', f'my_export/{f}.csv') for f in ['payroll_runs','payroll_items']]; [pd.read_sql_table(t, engine).to_csv(f'my_export/{t}.csv', index=False) for t in ['employees','chart_of_accounts','journal_entries','journal_lines','invoices']]"
python ../04_Validation_Vault/verify_ledgerforge.py checks --data my_export/
```

Expected result:
```text
PASS  Every journal entry balances  -  debits-credits=0.0, unbalanced entries=0
PASS  Payroll equals ledger, every month  -  largest monthly difference=0.00
PASS  Receivables equal open invoices  -  ledger 1100=139,394,278.00, open (sent/overdue/part-paid) invoices=139,394,278.00
PASS  Payroll employees exist  -  payroll rows with unknown employee=0
PASS  Nobody is paid after leaving  -  payroll rows after exit_date=0

5/5 checks passed
```

### Running Validation Vault Trial Balance & Headline Summary
```powershell
# Compare trial balance output (LF-15)
python ../04_Validation_Vault/verify_ledgerforge.py trial-balance my_trial_balance.csv

# Official headline totals
python ../04_Validation_Vault/verify_ledgerforge.py summary
```

Expected result:
```text
Accounts compared: 40, mismatched: 0

Revenue  1,260,930,052.00
Expenses 1,036,246,464.42
Profit   224,683,587.58
Payroll runs 18, employer cost 861,586,392.42
```
