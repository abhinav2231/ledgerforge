"""Background Job Queue & Progress Service for 18-Month Bulk Payroll Processing (LF-16)."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import uuid
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import BackgroundJob, PayrollItem, PayrollRun
from app.services.payroll_engine import round_currency
from app.services.payroll_run_service import (
    ensure_payroll_runs_seeded,
    reconcile_all_18_months_payroll_vs_ledger,
)


def _try_publish_redis(job_id: str, payload: Dict[str, Any]) -> str:
    """Sync job progress to Redis if REDIS_URL is configured and reachable; fallback to DB queue."""
    redis_url = os.getenv("REDIS_URL", "")
    if not redis_url:
        return "db-background-worker"
    try:
        import redis  # type: ignore

        r = redis.from_url(redis_url, socket_connect_timeout=1)
        r.setex(f"ledgerforge:job:{job_id}", 3600, json.dumps(payload))
        return "redis+background-worker"
    except Exception:
        return "db-background-worker"


def create_bulk_payroll_job(db: Session) -> Dict[str, Any]:
    """Create a QUEUED background job record for the 18-month bulk payroll run."""
    ensure_payroll_runs_seeded(db)
    job_id = f"JOB-{uuid.uuid4().hex[:8].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()

    job = BackgroundJob(
        job_id=job_id,
        job_type="PAYROLL_BULK_18M",
        status="QUEUED",
        total_steps=18,
        completed_steps=0,
        progress_percent=0.0,
        current_step="Queued 18-month bulk payroll run",
        result_summary=None,
        error_message=None,
        created_at=now_iso,
        completed_at=None,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    backend = _try_publish_redis(job_id, {"job_id": job_id, "status": "QUEUED", "progress_percent": 0.0})
    return {
        "job_id": job.job_id,
        "job_type": job.job_type,
        "status": job.status,
        "queue_backend": backend,
        "total_steps": job.total_steps,
        "completed_steps": job.completed_steps,
        "progress_percent": job.progress_percent,
        "current_step": job.current_step,
        "created_at": job.created_at,
    }


def execute_bulk_payroll_job(job_id: str, db_session: Optional[Session] = None) -> Dict[str, Any]:
    """Worker function that executes the 18-month payroll verification/processing and updates progress after each month."""
    own_session = db_session is None
    db = db_session or SessionLocal()
    try:
        ensure_payroll_runs_seeded(db)
        job = db.query(BackgroundJob).filter(BackgroundJob.job_id == job_id).first()
        if not job:
            raise ValueError(f"Job '{job_id}' not found.")

        runs = db.query(PayrollRun).order_by(PayrollRun.run_id).all()
        total = len(runs) if runs else 18
        job.status = "RUNNING"
        job.total_steps = total
        job.completed_steps = 0
        job.progress_percent = 0.0
        db.commit()

        total_employees_processed = 0
        total_gross = Decimal("0.00")
        total_net = Decimal("0.00")
        run_ids_processed = []

        for idx, run in enumerate(runs, start=1):
            items = db.query(PayrollItem).filter(PayrollItem.run_id == run.run_id).all()
            m_gross = sum((round_currency(i.gross_pay) for i in items), Decimal("0.00"))
            m_net = sum((round_currency(i.net_pay) for i in items), Decimal("0.00"))

            total_employees_processed += len(items)
            total_gross += m_gross
            total_net += m_net
            run_ids_processed.append(run.run_id)

            job.completed_steps = idx
            job.progress_percent = round((idx / total) * 100.0, 2)
            job.current_step = f"Processed {run.run_id} ({len(items)} employees, Gross INR {m_gross:,.2f})"
            db.commit()

            _try_publish_redis(
                job_id,
                {
                    "job_id": job_id,
                    "status": "RUNNING",
                    "completed_steps": idx,
                    "total_steps": total,
                    "progress_percent": job.progress_percent,
                    "current_step": job.current_step,
                },
            )

        recon = reconcile_all_18_months_payroll_vs_ledger(db)
        summary = {
            "months_processed": len(run_ids_processed),
            "first_run": run_ids_processed[0] if run_ids_processed else "PR-2025-04",
            "last_run": run_ids_processed[-1] if run_ids_processed else "PR-2026-09",
            "total_payslip_rows": total_employees_processed,
            "total_gross_pay": float(round_currency(total_gross)),
            "total_net_pay": float(round_currency(total_net)),
            "ledger_reconciled_all_18_months": recon["all_matched"],
            "max_ledger_diff": recon["max_diff"],
        }

        job.status = "COMPLETED"
        job.completed_steps = total
        job.progress_percent = 100.0
        job.current_step = "Completed all 18 months payroll processing and ledger reconciliation"
        job.result_summary = json.dumps(summary)
        job.completed_at = datetime.now(timezone.utc).isoformat()
        db.commit()
        db.refresh(job)

        _try_publish_redis(job_id, {"job_id": job_id, "status": "COMPLETED", "progress_percent": 100.0, "summary": summary})
        return get_job_progress(db, job_id)
    except Exception as exc:
        job = db.query(BackgroundJob).filter(BackgroundJob.job_id == job_id).first()
        if job:
            job.status = "FAILED"
            job.error_message = str(exc)
            db.commit()
        raise
    finally:
        if own_session:
            db.close()


def get_job_progress(db: Session, job_id: str) -> Dict[str, Any]:
    """Return live progress and result summary for a background job."""
    job = db.query(BackgroundJob).filter(BackgroundJob.job_id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail=f"Background job '{job_id}' not found.")

    summary_obj = None
    if job.result_summary:
        try:
            summary_obj = json.loads(job.result_summary)
        except Exception:
            summary_obj = {"raw": job.result_summary}

    return {
        "job_id": job.job_id,
        "job_type": job.job_type,
        "status": job.status,
        "total_steps": job.total_steps,
        "completed_steps": job.completed_steps,
        "progress_percent": job.progress_percent,
        "current_step": job.current_step,
        "result_summary": summary_obj,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }
