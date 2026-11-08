import pytest
from app.database import SessionLocal, Base, engine
from app.models import Employee


@pytest.fixture(scope="session", autouse=True)
def ensure_database_seeded():
    """Ensure database schema is created and baseline data is loaded before running tests."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        emp_count = db.query(Employee).count()
        if emp_count < 745:
            from scripts.seed_loader import run_seed_loader
            run_seed_loader()
    finally:
        db.close()

