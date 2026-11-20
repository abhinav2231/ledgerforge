# 5-Minute Live Demo Script — Aura Workforce OS (`v1.0.0`)

**URL to keep open:** https://aura-workforce-ledgerforge.onrender.com/docs  
**Terminal ready:** VS Code PowerShell at project root  

| Time | Segment | What to Show & Say |
| :--- | :--- | :--- |
| **0:00 – 0:45** | **1. Architecture & Live Health** | Open `/docs` on Render. Explain the stack: FastAPI + Docker on Render, Neon Serverless PostgreSQL, UptimeRobot uptime monitoring, and GitHub Actions CI. Execute `GET /api/v1/health` to show `200 OK`, `database: connected`, and sub-second DB latency. |
| **0:45 – 1:45** | **2. Security (JWT & RBAC)** | Execute `POST /api/v1/auth/login` with `zaid.selvam@znova-demo.example` / `Pass@123`. Copy the `access_token`, click **Authorize** at the top right, and run `GET /api/v1/auth/me` (`200 OK`). Briefly note that `EMPLOYEE` tokens get `403 Forbidden` on `ADMIN`-only routes while `ADMIN` credentials unlock full operations. |
| **1:45 – 2:45** | **3. Core ERP: Payroll & PDF Payslip** | Run `GET /api/v1/payslips/EMP-0002/PR-2025-04` to show deterministic `Decimal` salary breakdown, then hit `/pdf` to download and open the generated native PDF payslip. Mention all **7,340 payroll records** match official validation checks. |
| **2:45 – 3:45** | **4. Accounting, Reports & Performance** | Execute `GET /api/v1/reports/trial-balance` twice: first run computes from indexed ledger tables (`Debits == Credits`), second run returns `"cache_hit": true` in `<1 ms`. Briefly show Profit & Loss and Balance Sheet endpoints. |
| **3:45 – 4:30** | **5. Streaming Exports & Background Jobs** | Trigger `GET /api/v1/exports/payroll?format=xlsx&run_id=PR-2025-04` to download an Excel spreadsheet, and run `GET /api/v1/exports/incremental?since=2026-08-01` to show delta sync counts. Mention the `/api/v1/jobs/payroll-bulk` async job queue. |
| **4:30 – 5:00** | **6. Reliability & Handover Proof** | Show `docs/day18_backup_restore_proof.txt` (100% row parity on fresh restore), `docs/day18_performance_table.txt` (`EXPLAIN` index speedups), and `RELEASE_NOTES.md` (`v1.0.0`). Wrap up and invite questions. |
