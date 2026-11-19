# Day 19 Peer Onboarding Review & README Fixes

**Tester:** Rahul M  
**Environment:** Windows 11 / Python 3.11 (Clean Clone)  
**Test Date:** 19 November 2026  
**Result:** Successfully started server and tested `/api/v1/health` and `/docs` using only `README.md`.

| # | Where the Tester Got Stuck | Fix Applied to `README.md` / Repo |
| :--- | :--- | :--- |
| 1 | Ran `python scripts/seed_loader.py` directly and hit `ModuleNotFoundError: No module named 'app'`. | Updated Quick Start to explicitly instruct `python -m scripts.seed_loader` from the repository root. |
| 2 | Activated `.venv` on PowerShell and hit Windows script execution policy or missed macOS/Linux activate syntax. | Added explicit PowerShell + macOS/Linux activation commands side-by-side and highlighted Docker 1-command start as Option A. |
| 3 | Excel export failed on a clean install when `openpyxl` was not yet in `requirements.txt`. | Added `openpyxl` to `requirements.txt` so `pip install -r requirements.txt` installs all export dependencies automatically. |
| 4 | Looked for exact copy-paste `curl` commands to test with JWT headers. | Added 10 numbered copy-paste curl commands with real parameters (`EMP-0002`, `PR-2025-04`, etc.) covering all core modules. |
| 5 | Tried running migrations with `alembic` CLI before PATH was refreshed. | Documented `python -m alembic upgrade head` which works uniformly across any shell without PATH issues. |
