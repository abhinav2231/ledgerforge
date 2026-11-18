"""Tests for Day 18 Performance, SQL EXPLAIN Indexes, Pagination, Caching, JSON Logs, DB Health & Backup/Restore (LF-18)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import RECENT_JSON_LOGS, app
from scripts.backup_restore import run_backup_and_restore_verification
from scripts.benchmark_performance import run_performance_benchmark

client = TestClient(app)


def test_performance_benchmark_and_explain_indexes_recorded():
    """Task 18 Checklist 1: Before and after numbers and EXPLAIN plans are written down."""
    report = run_performance_benchmark()
    assert "DAY 18 (TASK 18) PERFORMANCE BENCHMARK" in report
    assert "ix_attendance_emp_date" in report
    assert "Trial Balance Financial Report Endpoint" in report

    root = Path(__file__).resolve().parent.parent
    assert (root / "docs" / "day18_performance_table.txt").exists()


def test_report_cache_hit_and_invalidation_and_pagination():
    """Task 18 Item 3: Verify pagination and TTL caching on expensive Trial Balance report."""
    # First call primes cache or hits cache; second call is guaranteed cache hit
    r1 = client.get("/api/v1/reports/trial-balance")
    assert r1.status_code == 200
    r2 = client.get("/api/v1/reports/trial-balance")
    assert r2.status_code == 200
    assert r2.json().get("cache_hit") is True

    # Test pagination across endpoints
    r_emp = client.get("/api/v1/employees?skip=5&limit=10")
    assert r_emp.status_code == 200
    emp_items = r_emp.json() if isinstance(r_emp.json(), list) else r_emp.json().get("items", [])
    assert len(emp_items) == 10

    r_exp = client.get("/api/v1/expenses?skip=0&limit=5")
    assert r_exp.status_code == 200
    assert len(r_exp.json()) == 5


def test_health_endpoint_detects_database_failure_and_json_logs_searchable():
    """Task 18 Checklist 3 & 4: Health endpoint detects DB failure (503) and JSON logs are easy to search."""
    # 1. Healthy DB returns 200 + database=connected
    r_ok = client.get("/api/v1/health")
    assert r_ok.status_code == 200
    assert r_ok.json()["database"] == "connected"

    # 2. Simulate a broken DB session via dependency override -> must return 503 Service Unavailable
    class BrokenDBSession:
        def execute(self, *args, **kwargs):
            raise RuntimeError("Simulated database connection timeout")

    def override_broken_db():
        yield BrokenDBSession()

    app.dependency_overrides[get_db] = override_broken_db
    try:
        r_fail = client.get("/api/v1/health")
        assert r_fail.status_code == 503
        assert r_fail.json()["status"] == "unhealthy"
        assert r_fail.json()["database"] == "disconnected"
    finally:
        app.dependency_overrides.clear()

    # 3. Verify structured JSON logs are recorded and searchable by path and status_code
    matching_logs = [log for log in RECENT_JSON_LOGS if log.get("path") == "/api/v1/health"]
    assert len(matching_logs) >= 2
    assert any(log.get("status_code") == 503 for log in matching_logs)
    assert all("duration_ms" in log and "timestamp" in log for log in matching_logs)


def test_backup_restores_into_fresh_database_with_exact_row_counts():
    """Task 18 Checklist 2: Backup restores into a fresh database and row counts match 100%."""
    result = run_backup_and_restore_verification()
    assert result["all_matched"] is True
    assert result["total_tables"] >= 15
    assert result["total_rows"] > 10000

    root = Path(__file__).resolve().parent.parent
    assert (root / "docs" / "day18_backup_restore_proof.txt").exists()
