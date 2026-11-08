from app.database import SessionLocal
from app.models import Department, Role, Employee, EmployeeAssignment
from scripts.seed_loader import run_seed_loader


def test_seed_loader_idempotent_and_counts():
    """Run seed_loader twice and verify counts stay at 11, 58, 745."""
    run_seed_loader()
    run_seed_loader()

    db = SessionLocal()
    try:
        assert db.query(Department).count() == 11
        assert db.query(Role).count() == 58
        assert db.query(Employee).count() == 745
        assert db.query(EmployeeAssignment).count() >= 745
    finally:
        db.close()
