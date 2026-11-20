"""OpenAPI schema enricher providing realistic sample data for interactive documentation."""

from typing import Any, Dict
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

PARAM_EXAMPLES: Dict[str, Any] = {
    "employee_id": "EMP-0002",
    "emp_id": "EMP-0002",
    "run_id": "PR-2025-04",
    "entry_id": "JE-000105",
    "invoice_id": "INV-2025-0001",
    "expense_id": "EXP-0001",
    "vendor_id": "VND-0001",
    "department_id": "DEPT-ENG",
    "dept_id": "DEPT-ENG",
    "account_code": 1100,
    "slab_id": "SLAB-2",
    "job_id": "JOB-A1B2C3D4",
    "year": 2025,
    "month": 4,
    "as_of": "2026-09-30",
    "as_of_date": "2026-09-30",
    "start_date": "2025-04-01",
    "end_date": "2026-09-30",
    "since": "2026-08-01",
    "skip": 0,
    "limit": 20,
    "offset": 0,
    "status": "POSTED",
    "format": "csv",
}

ENDPOINT_RESPONSE_EXAMPLES: Dict[str, Any] = {
    "/health": {"status": "healthy", "service": "Aura Workforce OS (LedgerForge API)", "database": "connected", "db_latency_ms": 1.12},
    "/departments": [{"department_id": "DEPT-ENG", "department_name": "Engineering", "cost_center_code": "CC-ENG"}],
    "/employees": [{"employee_id": "EMP-0002", "first_name": "Aarav", "last_name": "Sharma", "employment_status": "ACTIVE"}],
    "/salaries": {"employee_id": "EMP-0002", "basic_salary": 91000.0, "hra": 36400.0, "gross_monthly": 182000.0},
    "/attendance": {"employee_id": "EMP-0002", "month": "2025-04", "present_days": 22, "lop_days": 0},
    "/payslips": {"employee_id": "EMP-0002", "run_id": "PR-2025-04", "gross_pay": 182000.0, "net_pay": 158504.61},
    "/ledger": {"entry_id": "JE-000105", "status": "POSTED", "total_debit": 53363392.08, "total_credit": 53363392.08},
    "/invoices": {"invoice_id": "INV-2025-0001", "status": "SENT", "total_amount": 1180000.0},
    "/expenses": {"expense_id": "EXP-0001", "vendor_id": "VND-0001", "status": "APPROVED", "total_amount": 250000.0},
    "/payroll-runs": {"run_id": "PR-2025-04", "status": "PAID", "idempotency_key": "payroll:2025-04:ZNT", "journal_entry_id": "JE-000105"},
    "/auth": {"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "token_type": "bearer", "role": "ADMIN"},
    "/tax-config": {"slab_id": "SLAB-2", "lower_limit": 400000.0, "upper_limit": 800000.0, "tax_rate": 0.05},
    "/statutory": {"run_id": "PR-2025-04", "report_type": "PF", "total_employee_pf": 694800.0, "total_employer_pf": 694800.0},
    "/reports": {"is_balanced": True, "total_debit": 2150481920.50, "total_credit": 2150481920.50, "cache_hit": True},
    "/jobs": {"job_id": "JOB-A1B2C3D4", "status": "COMPLETED", "completed_steps": 18, "total_steps": 18, "progress_percent": 100.0},
    "/exports": {"export_type": "incremental_delta", "since": "2026-08-01", "counts": {"total_records": 1544}},
}


def _match_example_for_path(path: str) -> Dict[str, Any]:
    normalized = path[7:] if path.startswith("/api/v1") else path
    for prefix, ex in ENDPOINT_RESPONSE_EXAMPLES.items():
        if normalized.startswith(prefix):
            return ex
    return {"status": "ok", "service": "Aura Workforce OS (LedgerForge API)", "path": path}


def configure_openapi_with_examples(app: FastAPI) -> None:
    """Attach custom OpenAPI generator injecting real examples into every route."""

    def custom_openapi() -> Dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema

        openapi_schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )

        components = openapi_schema.setdefault("components", {})
        security_schemes = components.setdefault("securitySchemes", {})
        bearer_def = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Enter your JWT token from POST /api/v1/auth/login.",
        }
        security_schemes["BearerAuth"] = bearer_def
        security_schemes["HTTPBearer"] = bearer_def

        for path, path_item in openapi_schema.get("paths", {}).items():
            for method, op in path_item.items():
                if not isinstance(op, dict) or method.lower() not in {"get", "post", "put", "patch", "delete"}:
                    continue

                # Strip any raw Authorization header param that Swagger UI ignores
                if "parameters" in op:
                    op["parameters"] = [
                        pr for pr in op["parameters"]
                        if not (pr.get("in") == "header" and str(pr.get("name", "")).lower() == "authorization")
                    ]

                # Mark all non-public routes as accepting BearerAuth
                if not any(path.endswith(pub) for pub in ("/auth/login", "/health", "/")):
                    op["security"] = [{"BearerAuth": []}, {"HTTPBearer": []}]

                # Inject parameter examples (only for required params or known fields, never "sample-value")
                for param in op.get("parameters", []):
                    p_name = param.get("name", "")
                    if param.get("required") and p_name in PARAM_EXAMPLES and "example" not in param:
                        param["example"] = PARAM_EXAMPLES[p_name]

                # Inject request body example when missing
                req_body = op.get("requestBody")
                if isinstance(req_body, dict):
                    for _, media_obj in req_body.get("content", {}).items():
                        if "example" not in media_obj and "examples" not in media_obj:
                            if "/auth/login" in path:
                                media_obj["example"] = {"username": "U-0099", "password": "Pass@123"}
                            else:
                                media_obj["example"] = _match_example_for_path(path)

                # Ensure every success response has an explicit real example
                responses = op.get("responses", {})
                for code in ("200", "201", "202"):
                    if code in responses:
                        content = responses[code].setdefault("content", {})
                        if not content:
                            content["application/json"] = {"example": _match_example_for_path(path)}
                        else:
                            for media_type, media_obj in content.items():
                                if media_type == "application/pdf":
                                    continue
                                if "example" not in media_obj and "examples" not in media_obj:
                                    media_obj["example"] = _match_example_for_path(path)

        app.openapi_schema = openapi_schema
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
