# Release Notes — Aura Workforce OS (LedgerForge ERP) `v1.0.0`

**Release Date:** 20 November 2026  
**Intern:** Abhinav P  
**Intern ID:** GM00030  
**Track:** Python Developer Internship  
**Project:** Aura Workforce OS (LedgerForge ERP — Zenith Nova Technologies)  
**Live API Documentation:** https://aura-workforce-ledgerforge.onrender.com/docs  
**Source Repository:** https://github.com/abhinav2231/ledgerforge  

---

## Highlights (`v1.0.0`)

`v1.0.0` marks the production release of **Aura Workforce OS (LedgerForge ERP)** for Zenith Nova Technologies—an end-to-end backend covering HR, deterministic payroll, double-entry accounting, statutory tax compliance, financial statements, background jobs, streaming exports, and cloud deployment.

### Phase 1 — Core Organization & Compensation
- Company departments, employee directory, assignments, and effective-dated salary structures.
- Alembic database migrations and deterministic CSV seed loader (`scripts/seed_loader.py`).

### Phase 2 — Attendance, Payroll Engine, Payslips, Ledger & Receivables
- Attendance tracking, leave management, and LOP calculations across 18 months.
- Deterministic `Decimal` payroll engine validated against 7,340 official payroll records.
- Native PDF payslip generation (`GET /api/v1/payslips/{employee_id}/{run_id}/pdf`).
- Double-entry general ledger enforcing `Total Debits == Total Credits` and client invoicing/receivables.

### Phase 3 — Expenses, Payroll Runs, Security, Tax & Financial Reports
- Vendor expense tracking and approval workflows.
- Idempotent payroll run execution with automatic ledger journal posting.
- JWT Bearer authentication (`HTTPBearer` for Swagger UI) and role-based access control (`ADMIN`, `HR`, `FINANCE`, `MANAGER`, `EMPLOYEE`).
- Database-driven income tax slabs and statutory compliance reports (PF, ESI, TDS).
- Real-time financial statements: Trial Balance, Profit & Loss, and Balance Sheet.

### Phase 4 — Production Hardening, Cloud Deployment, Performance & Handover
- **API Versioning & Background Queue:** Versioned `/api/v1` router and asynchronous 18-month bulk payroll job queue (`/api/v1/jobs`).
- **Cloud Deployment:** Containerized via Docker (`Dockerfile`, `docker-compose.yml`), deployed on Render (`render.yaml`), backed by Neon Serverless PostgreSQL, and monitored by UptimeRobot.
- **Performance & Reliability:** Composite B-Tree SQL indexes (`EXPLAIN`-verified), 60-second TTL caching on financial statements with automatic ledger-write invalidation, universal `skip`/`limit` pagination, structured JSON request logging, database-aware `/api/v1/health` (`503` on DB failure), and verified full backup/fresh-restore tooling (`scripts/backup_restore.py`).
- **Exports & Documentation:** Streaming CSV/Excel (`.xlsx`) exports with date filtering, incremental delta export (`/api/v1/exports/incremental?since=YYYY-MM-DD`), 100% OpenAPI endpoint examples, Mermaid architecture diagram, and beginner-friendly `README.md` with 10 copy-paste examples.

---

## Verification Summary
- **Automated Test Coverage:** 87 / 87 automated tests passing (100% green, 89% test coverage).
- **Payroll Dataset Accuracy:** 7,340 / 7,340 rows verified against official dataset (`verify_ledgerforge.py`).
- **Ledger Integrity:** Trial Balance balanced (`Debits == Credits`, difference `0.00`).
- **Backup & Restore:** 100% row-count parity verified on fresh database restore.
- **CI/CD:** Automated GitHub Actions workflow (`.github/workflows/ci.yml`) running pytest on every push.

---

## Known Limitations & Operational Notes
- **Report Cache Scope:** Financial statement TTL caching currently runs in-process; multi-replica horizontal scaling should migrate cache state to shared Redis.
- **Free-Tier Cloud Limits:** Hosted on Render free tier + Neon Serverless PostgreSQL; UptimeRobot is configured to prevent cold-start delays.
