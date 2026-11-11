import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.database import SessionLocal
from app.models import Department

INITIAL_DEPARTMENTS = [
    {"department_id": "D00", "department_name": "Executive Office", "cost_center": "CC-000", "description": "Leadership & strategy"},
    {"department_id": "D01", "department_name": "Engineering", "cost_center": "CC-001", "description": "Product & Engineering"},
    {"department_id": "D02", "department_name": "Product Management", "cost_center": "CC-002", "description": "Product Design & Roadmap"},
    {"department_id": "D03", "department_name": "People Operations", "cost_center": "CC-003", "description": "HR & Talent"},
    {"department_id": "D04", "department_name": "Finance & Accounting", "cost_center": "CC-004", "description": "Ledger & Payroll"},
    {"department_id": "D05", "department_name": "Sales", "cost_center": "CC-005", "description": "Enterprise Sales"},
    {"department_id": "D06", "department_name": "Marketing", "cost_center": "CC-006", "description": "Growth & Brand"},
    {"department_id": "D07", "department_name": "Customer Success", "cost_center": "CC-007", "description": "Client Support"},
    {"department_id": "D08", "department_name": "Legal & Compliance", "cost_center": "CC-008", "description": "Contracts & Statutory"},
    {"department_id": "D09", "department_name": "IT & Infrastructure", "cost_center": "CC-009", "description": "Internal IT"},
    {"department_id": "D10", "department_name": "Operations", "cost_center": "CC-010", "description": "General Operations"}
]

def seed():
    db = SessionLocal()
    try:
        db.query(Department).delete()
        for dept in INITIAL_DEPARTMENTS:
            db.add(Department(**dept))
        db.commit()
        print("Successfully seeded 11 departments.")
    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    seed()
