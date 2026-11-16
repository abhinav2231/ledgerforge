"""FastAPI router for Background Bulk Payroll Jobs and Progress Tracking (LF-16)."""

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.job_queue_service import (
    create_bulk_payroll_job,
    execute_bulk_payroll_job,
    get_job_progress,
)

router = APIRouter(prefix="/jobs", tags=["Background Jobs & Queue (LF-16)"])


@router.post("/payroll-bulk", status_code=202)
def start_bulk_18_month_payroll_job(
    background_tasks: BackgroundTasks,
    sync: bool = Query(False, description="If true, execute immediately in current worker thread."),
    db: Session = Depends(get_db),
):
    """Task 16 Item 1: Enqueue the 18-month bulk payroll run as a background job and return job_id."""
    job_info = create_bulk_payroll_job(db)
    job_id = job_info["job_id"]
    if sync:
        return execute_bulk_payroll_job(job_id=job_id, db_session=db)
    background_tasks.add_task(execute_bulk_payroll_job, job_id)
    return job_info


@router.get("/{job_id}")
def check_bulk_payroll_job_progress(
    job_id: str,
    db: Session = Depends(get_db),
):
    """Task 16 Item 1: Poll progress (0% -> 100%, 18/18 steps) and final reconciliation summary of a background job."""
    return get_job_progress(db=db, job_id=job_id)
