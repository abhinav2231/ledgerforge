"""Authentication, password hashing, 30-minute JWT issuance, and Role-Based Access Control (RBAC)."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import secrets
from typing import Any, Callable, Dict, List, Optional

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.services.ledger_service import find_csv_dir

try:
    import bcrypt as _bcrypt
except ImportError:
    _bcrypt = None


TOKEN_EXPIRE_MINUTES = 30
DEFAULT_DEMO_PASSWORD = os.getenv("DEMO_USER_PASSWORD", "Pass@123")


def get_jwt_secret_key() -> str:
    """Load JWT secret key from environment or application settings."""
    secret = os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET_KEY")
    if not secret:
        try:
            from app.config import settings
            secret = getattr(settings, "SECRET_KEY", None) or getattr(settings, "secret_key", None)
        except Exception:
            secret = None
    return secret or "aura-workforce-os-super-secret-jwt-key-from-env-2026"


def hash_password(plain_password: str) -> str:
    """Hash a password using bcrypt (or salted PBKDF2-SHA256 fallback). Never store plaintext."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    if _bcrypt is not None:
        salt = _bcrypt.gensalt(rounds=4)
        return _bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")

    salt_hex = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt_hex.encode("utf-8"), 100_000)
    return f"$2b$pbkdf2${salt_hex}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against its stored cryptographic hash."""
    if not plain_password or not stored_hash:
        return False
    if stored_hash.startswith("$2b$pbkdf2$"):
        parts = stored_hash.split("$")
        if len(parts) != 5:
            return False
        salt_hex, expected_hex = parts[3], parts[4]
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt_hex.encode("utf-8"), 100_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    if _bcrypt is not None and stored_hash.startswith("$2"):
        return _bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
    return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(
    user_id: str,
    username: str,
    role: str,
    employee_id: Optional[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> Dict[str, Any]:
    """Create a signed JWT token valid for 30 minutes."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta is not None else timedelta(minutes=TOKEN_EXPIRE_MINUTES))

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "username": username,
        "role": role.upper(),
        "employee_id": employee_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }

    secret = get_jwt_secret_key().encode("utf-8")
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    token = f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": TOKEN_EXPIRE_MINUTES,
        "expires_at": expire.isoformat(),
        "user": {
            "user_id": user_id,
            "username": username,
            "role": role.upper(),
            "employee_id": employee_id,
        },
    }


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify JWT signature and expiration timestamp."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise ValueError("Invalid token format.")
        header_b64, payload_b64, sig_b64 = parts
        secret = get_jwt_secret_key().encode("utf-8")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid token signature.")

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if int(payload.get("exp", 0)) < now_ts:
            raise ValueError("Token has expired.")
        return payload
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired authentication token: {exc}")
    except Exception:
        raise HTTPException(status_code=401, detail="Could not validate authentication credentials.")


def ensure_users_seeded(db: Session) -> None:
    """Auto-seed users table from users.csv if empty."""
    if db.query(User).count() > 0:
        return
    from scripts.seed_loader import load_table_users
    csv_dir = find_csv_dir()
    load_table_users(csv_dir)


def authenticate_user(db: Session, username_or_id: str, password: str) -> Dict[str, Any]:
    """Authenticate a user by username or user_id and return a 30-minute JWT token."""
    ensure_users_seeded(db)
    ident = username_or_id.strip()
    user = (
        db.query(User)
        .filter((User.username == ident) | (User.user_id == ident))
        .first()
    )
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    if (user.is_active or "N").upper() != "Y":
        raise HTTPException(status_code=401, detail=f"User account '{user.user_id}' is deactivated.")

    user.last_login_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.commit()

    return create_access_token(
        user_id=user.user_id,
        username=user.username,
        role=user.role,
        employee_id=user.employee_id,
    )


def extract_clean_token(raw_auth: Optional[str]) -> Optional[str]:
    """Cleanly parse token whether passed as 'Bearer <token>', raw '<token>', or double 'Bearer Bearer <token>'."""
    if not raw_auth:
        return None
    token = raw_auth.strip()
    while token.lower().startswith("bearer "):
        token = token[7:].strip()
    return token if token else None


def get_current_user_from_token(
    db: Session,
    authorization: Optional[str] = None,
) -> User:
    """Extract Bearer token, verify JWT signature/expiration, and verify active user in database."""
    token = extract_clean_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required: Missing Bearer token.")

    ensure_users_seeded(db)
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired Bearer token.")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User associated with token no longer exists.")

    if (user.is_active or "N").upper() != "Y":
        raise HTTPException(
            status_code=401,
            detail=f"User account '{user.user_id}' has been deactivated. Token is no longer permitted.",
        )

    return user


def require_role(*allowed_roles: str) -> Callable:
    """FastAPI dependency enforcing RBAC on protected routes."""
    normalized_allowed = {r.upper() for r in allowed_roles}

    def _dependency(
        authorization: Optional[str] = Header(None),
        db: Session = Depends(get_db),
    ) -> User:
        user = get_current_user_from_token(db=db, authorization=authorization)
        if normalized_allowed and user.role.upper() not in normalized_allowed:
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Access denied (403 Forbidden): Role '{user.role}' is not permitted. "
                    f"Required role(s): {sorted(normalized_allowed)}."
                ),
            )
        return user

    return _dependency


ROUTE_ROLE_MATRIX: List[Dict[str, Any]] = [
    {"method": "POST", "route": "/auth/login", "allowed_roles": ["PUBLIC"], "description": "Authenticate and issue 30-min JWT"},
    {"method": "GET", "route": "/auth/me", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE"], "description": "Inspect current authenticated profile"},
    {"method": "POST", "route": "/auth/users/{user_id}/deactivate", "allowed_roles": ["ADMIN"], "description": "Deactivate user account immediately"},
    {"method": "GET", "route": "/departments", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE"], "description": "List company departments"},
    {"method": "GET", "route": "/employees", "allowed_roles": ["ADMIN", "HR"], "description": "List and search employee directory"},
    {"method": "POST", "route": "/employees", "allowed_roles": ["ADMIN", "HR"], "description": "Create new employee record"},
    {"method": "PATCH", "route": "/employees/{employee_id}", "allowed_roles": ["ADMIN", "HR"], "description": "Update employee details"},
    {"method": "DELETE", "route": "/employees/{employee_id}", "allowed_roles": ["ADMIN", "HR"], "description": "Soft-delete exiting employee"},
    {"method": "GET", "route": "/salaries/{employee_id}", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE (Self)"], "description": "View salary structure history"},
    {"method": "POST", "route": "/salaries", "allowed_roles": ["ADMIN", "HR"], "description": "Assign new salary revision"},
    {"method": "GET", "route": "/attendance/summary/{employee_id}", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE (Self)"], "description": "Monthly attendance summary"},
    {"method": "POST", "route": "/leaves/apply", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE"], "description": "Submit leave application"},
    {"method": "POST", "route": "/leaves/{leave_id}/approve", "allowed_roles": ["ADMIN", "HR"], "description": "Approve or reject leave request"},
    {"method": "GET", "route": "/payslips/{employee_id}/{run_id}", "allowed_roles": ["ADMIN", "HR", "EMPLOYEE (Self)"], "description": "Fetch payslip JSON / PDF (Owner or HR/Admin only)"},
    {"method": "GET", "route": "/ledger/accounts", "allowed_roles": ["ADMIN", "HR"], "description": "View Chart of Accounts & balances"},
    {"method": "POST", "route": "/ledger/entries", "allowed_roles": ["ADMIN"], "description": "Post manual double-entry journal entry"},
    {"method": "POST", "route": "/ledger/entries/{entry_id}/reverse", "allowed_roles": ["ADMIN"], "description": "Reverse a posted journal entry"},
    {"method": "POST", "route": "/invoices", "allowed_roles": ["ADMIN"], "description": "Create and send client invoices"},
    {"method": "GET", "route": "/receivables", "allowed_roles": ["ADMIN"], "description": "View client open receivables report"},
    {"method": "POST", "route": "/expenses", "allowed_roles": ["ADMIN", "HR"], "description": "Submit, approve, and pay vendor bills"},
    {"method": "POST", "route": "/payroll-runs/{run_id}/approve", "allowed_roles": ["ADMIN", "HR"], "description": "Approve payroll run & post to ledger"},
    {"method": "PATCH", "route": "/tax-config/slabs/{slab_id}", "allowed_roles": ["ADMIN"], "description": "Modify configurable income tax slabs"},
    {"method": "GET", "route": "/reports/trial-balance", "allowed_roles": ["ADMIN", "HR"], "description": "View Trial Balance, P&L, and Balance Sheet"},
]


def format_role_matrix_table() -> str:
    """Format the Route Permission Matrix as an ASCII table."""
    lines = [
        "=" * 105,
        "ROLE-BASED ACCESS CONTROL (RBAC) ROUTE PERMISSION MATRIX",
        "=" * 105,
        f"| {'Method':<6} | {'Route Pattern':<36} | {'Allowed Roles':<24} | {'Purpose / Access Rule':<28} |",
        "-" * 105,
    ]
    for r in ROUTE_ROLE_MATRIX:
        roles_str = ", ".join(r["allowed_roles"])
        lines.append(
            f"| {r['method']:<6} | {r['route']:<36} | {roles_str:<24} | {r['description'][:28]:<28} |"
        )
    lines.append("=" * 105)
    return "\n".join(lines)

