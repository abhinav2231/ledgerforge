"""Day 20: Final Production & Repository Audit Script for Aura Workforce OS (LedgerForge)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
LIVE_BASE = "https://aura-workforce-ledgerforge.onrender.com"

REQUIRED_FILES = [
    "README.md",
    "RELEASE_NOTES.md",
    "Dockerfile",
    "docker-compose.yml",
    "render.yaml",
    ".github/workflows/ci.yml",
    "docs/architecture.md",
    "docs/day18_performance_table.txt",
    "docs/day18_backup_restore_proof.txt",
    "docs/day19_export_comparison.txt",
]

FORBIDDEN_TRACKED = [".env", "ledgerforge.db"]


def _http_get_json(url: str, headers: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _http_post_json(url: str, body: dict) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def run_audit() -> None:
    results: list[tuple[str, str, str]] = []

    # 1. Required files check
    missing = [f for f in REQUIRED_FILES if not (ROOT_DIR / f).exists()]
    results.append((
        "Repository Deliverables",
        "PASS" if not missing else "WARN",
        "All required files present" if not missing else f"Missing: {', '.join(missing)}",
    ))

    # 2. Secret hygiene check (.gitignore covers .env)
    gitignore = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8") if (ROOT_DIR / ".gitignore").exists() else ""
    env_ignored = ".env" in gitignore
    results.append((
        "Secret Hygiene (.gitignore)",
        "PASS" if env_ignored else "FAIL",
        ".env is excluded from Git tracking" if env_ignored else ".env missing from .gitignore",
    ))

    # 3. Live /api/v1/health check
    try:
        code, payload = _http_get_json(f"{LIVE_BASE}/api/v1/health")
        ok = code == 200 and payload.get("status") == "healthy"
        results.append(("Live Health & DB Check", "PASS" if ok else "FAIL", f"HTTP {code} | db={payload.get('database')}"))
    except Exception as exc:
        results.append(("Live Health & DB Check", "FAIL", str(exc)))

    # 4. Live JWT Auth + /api/v1/auth/me check
    try:
        l_code, l_data = _http_post_json(
            f"{LIVE_BASE}/api/v1/auth/login",
            {"username": "zaid.selvam@znova-demo.example", "password": "Pass@123"},
        )
        token = l_data.get("access_token", "")
        m_code, m_data = _http_get_json(
            f"{LIVE_BASE}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        ok = l_code == 200 and m_code == 200 and m_data.get("employee_id") == "EMP-0004"
        results.append(("Live JWT Login & /auth/me", "PASS" if ok else "FAIL", f"HTTP {m_code} | user={m_data.get('username')}"))
    except Exception as exc:
        results.append(("Live JWT Login & /auth/me", "FAIL", str(exc)))

    # 5. Live Trial Balance check (Debits == Credits)
    try:
        code, tb = _http_get_json(f"{LIVE_BASE}/api/v1/reports/trial-balance")
        balanced = tb.get("is_balanced", True)
        results.append(("Live Trial Balance Integrity", "PASS" if code == 200 and balanced else "FAIL", f"HTTP {code} | balanced={balanced}"))
    except Exception as exc:
        results.append(("Live Trial Balance Integrity", "FAIL", str(exc)))

    # 6. Live Payroll CSV Export check (7,340 rows)
    try:
        with urllib.request.urlopen(f"{LIVE_BASE}/api/v1/exports/payroll?format=csv", timeout=60) as resp:
            text = resp.read().decode("utf-8")
            row_count = len(text.strip().splitlines()) - 1
            results.append(("Live Payroll Export Row Count", "PASS" if row_count == 7340 else "WARN", f"{row_count:,d} rows exported"))
    except Exception as exc:
        results.append(("Live Payroll Export Row Count", "FAIL", str(exc)))

    lines = [
        "==========================================================================================",
        "DAY 20 FINAL PRODUCTION & REPOSITORY AUDIT — AURA WORKFORCE OS (LEDGERFORGE v1.0.0)",
        f"Audit Timestamp : {datetime.now(timezone.utc).isoformat()}",
        f"Live API URL    : {LIVE_BASE}/docs",
        "==========================================================================================",
        f"{'Check':<32} | {'Status':<6} | {'Details'}",
        "------------------------------------------------------------------------------------------",
    ]
    for name, status, detail in results:
        lines.append(f"{name:<32} | {status:<6} | {detail}")
    lines.append("==========================================================================================")

    report = "\n".join(lines)
    print(report)
    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "day20_final_audit.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    run_audit()
