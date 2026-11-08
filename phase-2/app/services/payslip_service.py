"""Payslip data assembly, Indian number formatting, and PDF generation service."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
import os
from typing import Any, Dict, Optional

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Department, Employee, Role
from app.services.attendance_service import normalize_emp_id
from app.services.payroll_engine import calculate_employee_month, round_currency, to_decimal


def find_csv_dir() -> Path:
    """Locate data/csv or 03_Data/csv folder."""
    env_dir = os.getenv("CSV_DATA_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)

    base = Path(__file__).resolve().parent.parent.parent
    candidates = [
        base / "data" / "csv",
        base / "data",
        base.parent / "data" / "csv",
        base.parent / "data",
        base / "03_Data" / "csv",
        base.parent / "03_Data" / "csv",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Could not find 'data/csv' or '03_Data/csv'.")


def format_inr(amount: Any, include_symbol: bool = False) -> str:
    """Format a numeric value using the Indian numbering system (e.g. 1,23,456.00)."""
    d = round_currency(to_decimal(amount))
    sign = "-" if d < Decimal("0") else ""
    s = f"{abs(d):.2f}"
    int_part, dec_part = s.split(".")

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        pairs = []
        while rest:
            pairs.append(rest[-2:])
            rest = rest[:-2]
        grouped = ",".join(reversed(pairs)) + "," + last_three

    prefix = "₹" if include_symbol else ""
    return f"{sign}{prefix}{grouped}.{dec_part}"


@lru_cache(maxsize=1)
def _load_payroll_reference_cache() -> Dict[str, Any]:
    """Cache CSV lookup tables so payslip engine calls are fast and deterministic."""
    csv_dir = find_csv_dir()
    pi_df = pd.read_csv(csv_dir / "payroll_items.csv")
    pr_df = pd.read_csv(csv_dir / "payroll_runs.csv")
    ss_df = pd.read_csv(csv_dir / "salary_structures.csv")
    emp_df = pd.read_csv(csv_dir / "employees.csv")
    role_df = pd.read_csv(csv_dir / "roles.csv")
    dept_df = pd.read_csv(csv_dir / "departments.csv")

    pi_index = {
        (str(r["employee_id"]).strip(), str(r["run_id"]).strip()): r
        for r in pi_df.to_dict("records")
    }
    pr_index = {str(r["run_id"]).strip(): r for r in pr_df.to_dict("records")}

    ss_by_emp: Dict[str, list] = {}
    for r in ss_df.to_dict("records"):
        ss_by_emp.setdefault(str(r["employee_id"]).strip(), []).append(r)

    emp_index = {str(r["employee_id"]).strip(): r for r in emp_df.to_dict("records")}
    role_index = {str(r["role_id"]).strip(): r for r in role_df.to_dict("records")}
    dept_index = {str(r["department_id"]).strip(): r for r in dept_df.to_dict("records")}

    return {
        "pi_index": pi_index,
        "pr_index": pr_index,
        "ss_by_emp": ss_by_emp,
        "emp_index": emp_index,
        "role_index": role_index,
        "dept_index": dept_index,
    }


def check_payslip_access(
    target_employee_id: str,
    caller_employee_id: Optional[str],
    caller_role: Optional[str],
    db: Optional[Session] = None,
) -> None:
    """Enforce ownership rule: Only the owner or HR may fetch a payslip."""
    role_clean = (caller_role or "").strip().upper()
    if role_clean in ("HR", "HR_ADMIN", "ADMIN", "PAYROLL_ADMIN"):
        return

    if not caller_employee_id:
        raise HTTPException(
            status_code=403,
            detail="Access refused: Missing caller identity. Only the employee or HR may view a payslip.",
        )

    norm_target = normalize_emp_id(target_employee_id, db) if db else target_employee_id.strip()
    norm_caller = normalize_emp_id(caller_employee_id, db) if db else caller_employee_id.strip()

    # Also normalize dash/no-dash for direct comparison
    t_canonical = norm_target.replace("-", "")
    c_canonical = norm_caller.replace("-", "")

    if t_canonical != c_canonical:
        raise HTTPException(
            status_code=403,
            detail="Access refused: You are not authorized to view another employee's payslip.",
        )


def generate_payslip_data(
    employee_id: str,
    run_id: str,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """Compute payslip figures using the payroll calculation engine and format for presentation."""
    cache = _load_payroll_reference_cache()
    norm_emp_id = normalize_emp_id(employee_id, db) if db else employee_id.strip()
    if norm_emp_id not in cache["emp_index"] and norm_emp_id.startswith("EMP") and "-" not in norm_emp_id:
        candidate = f"EMP-{norm_emp_id[3:]}"
        if candidate in cache["emp_index"]:
            norm_emp_id = candidate

    clean_run_id = run_id.strip()
    key = (norm_emp_id, clean_run_id)
    if key not in cache["pi_index"]:
        raise HTTPException(
            status_code=404,
            detail=f"Payslip not found for employee '{norm_emp_id}' in payroll run '{clean_run_id}'.",
        )

    pi_row = cache["pi_index"][key]
    pr_row = cache["pr_index"].get(clean_run_id, {})
    emp_row = cache["emp_index"].get(norm_emp_id, {})
    role_id = str(pi_row.get("role_id") or emp_row.get("role_id") or "")
    dept_id = str(pi_row.get("department_id") or emp_row.get("department_id") or "")
    role_row = cache["role_index"].get(role_id, {})
    dept_row = cache["dept_index"].get(dept_id, {})

    p_start = str(pi_row["period_start"])
    p_end = str(pi_row["period_end"])

    # Resolve active salary structure components on period dates
    active_structures = [
        s
        for s in cache["ss_by_emp"].get(norm_emp_id, [])
        if str(s["effective_from"]) <= p_end
        and (pd.isna(s["effective_to"]) or str(s["effective_to"]) >= p_start)
    ]
    monthly_components = {
        s["component_id"]: Decimal(str(s["monthly_amount"]))
        for s in active_structures
    }

    # Calculate payroll figures
    calc = calculate_employee_month(
        monthly_components=monthly_components,
        calendar_days=pi_row["calendar_days"],
        days_employed=pi_row["days_employed"],
        lop_days=pi_row["lop_days"],
        monthly_fixed_gross=pi_row["monthly_fixed_gross"],
        overtime_hours=pi_row["overtime_hours_paid"],
        overtime_eligible=role_row.get("overtime_eligible", "N"),
        variable_pay=pi_row["variable_pay"],
        variable_pay_type=pi_row["variable_pay_type"] if pd.notna(pi_row["variable_pay_type"]) else None,
        pf_applicable=emp_row.get("pf_applicable", "Y"),
        esi_applicable=emp_row.get("esi_applicable", "N"),
        employment_type=emp_row.get("employment_type", "Permanent"),
        other_deductions=pi_row["other_deductions"],
        payroll_item_id=pi_row["payroll_item_id"],
        run_id=clean_run_id,
        employee_id=norm_emp_id,
    )

    return {
        "company_name": "Zenith Nova Technologies Pvt. Ltd.",
        "system_name": "LedgerForge Aura Workforce",
        "payroll_item_id": pi_row["payroll_item_id"],
        "run_id": clean_run_id,
        "period_start": p_start,
        "period_end": p_end,
        "pay_date": str(pr_row.get("pay_date", p_end)),
        "employee": {
            "employee_id": norm_emp_id,
            "full_name": emp_row.get("full_name", norm_emp_id),
            "work_email": emp_row.get("work_email", ""),
            "department_id": dept_id,
            "department_name": dept_row.get("department_name", dept_id),
            "role_id": role_id,
            "role_title": role_row.get("role_title", role_id),
            "employment_type": emp_row.get("employment_type", "Permanent"),
            "work_location": emp_row.get("work_location", "Bengaluru"),
        },
        "attendance_summary": {
            "calendar_days": calc["calendar_days"],
            "days_employed": calc["days_employed"],
            "lop_days": calc["lop_days"],
            "payable_days": calc["payable_days"],
            "overtime_hours_paid": calc["overtime_hours_paid"],
        },
        "earnings": {
            "basic": calc["basic"],
            "hra": calc["hra"],
            "conveyance": calc["conveyance"],
            "medical": calc["medical"],
            "special_allowance": calc["special_allowance"],
            "earned_fixed_pay": calc["earned_fixed_pay"],
            "overtime_pay": calc["overtime_pay"],
            "variable_pay": calc["variable_pay"],
            "variable_pay_type": calc["variable_pay_type"],
            "gross_pay": calc["gross_pay"],
        },
        "deductions": {
            "pf_employee": calc["pf_employee"],
            "esi_employee": calc["esi_employee"],
            "professional_tax": calc["professional_tax"],
            "tds": calc["tds"],
            "other_deductions": calc["other_deductions"],
            "total_deductions": calc["total_deductions"],
        },
        "employer_contributions": {
            "pf_employer": calc["pf_employer"],
            "esi_employer": calc["esi_employer"],
            "employer_cost": calc["employer_cost"],
        },
        "net_pay": calc["net_pay"],
        "formatted_inr": {
            "monthly_fixed_gross": format_inr(calc["monthly_fixed_gross"]),
            "basic": format_inr(calc["basic"]),
            "hra": format_inr(calc["hra"]),
            "conveyance": format_inr(calc["conveyance"]),
            "medical": format_inr(calc["medical"]),
            "special_allowance": format_inr(calc["special_allowance"]),
            "earned_fixed_pay": format_inr(calc["earned_fixed_pay"]),
            "overtime_pay": format_inr(calc["overtime_pay"]),
            "variable_pay": format_inr(calc["variable_pay"]),
            "gross_pay": format_inr(calc["gross_pay"]),
            "pf_employee": format_inr(calc["pf_employee"]),
            "esi_employee": format_inr(calc["esi_employee"]),
            "professional_tax": format_inr(calc["professional_tax"]),
            "tds": format_inr(calc["tds"]),
            "other_deductions": format_inr(calc["other_deductions"]),
            "total_deductions": format_inr(calc["total_deductions"]),
            "net_pay": format_inr(calc["net_pay"]),
            "pf_employer": format_inr(calc["pf_employer"]),
            "esi_employer": format_inr(calc["esi_employer"]),
            "employer_cost": format_inr(calc["employer_cost"]),
        },
        # Flat top-level keys for direct comparison convenience
        "monthly_fixed_gross": calc["monthly_fixed_gross"],
        "basic": calc["basic"],
        "hra": calc["hra"],
        "conveyance": calc["conveyance"],
        "medical": calc["medical"],
        "special_allowance": calc["special_allowance"],
        "earned_fixed_pay": calc["earned_fixed_pay"],
        "overtime_pay": calc["overtime_pay"],
        "variable_pay": calc["variable_pay"],
        "gross_pay": calc["gross_pay"],
        "pf_employee": calc["pf_employee"],
        "esi_employee": calc["esi_employee"],
        "professional_tax": calc["professional_tax"],
        "tds": calc["tds"],
        "other_deductions": calc["other_deductions"],
        "total_deductions": calc["total_deductions"],
        "pf_employer": calc["pf_employer"],
        "esi_employer": calc["esi_employer"],
        "employer_cost": calc["employer_cost"],
        "calculation_note": calc["calculation_note"],
    }


def _escape_pdf_text(text: str) -> str:
    """Escape characters for PDF literal strings."""
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def render_payslip_pdf(payslip: Dict[str, Any]) -> bytes:
    """Generate a clean, well-structured PDF payslip with Indian number formatting.

    Uses zero external OS C-dependencies so it runs reliably on any Windows/Linux setup.
    Net Pay is highlighted in a prominent large-font callout banner.
    """
    emp = payslip["employee"]
    att = payslip["attendance_summary"]
    fmt = payslip["formatted_inr"]
    var_label = payslip["earnings"].get("variable_pay_type") or "Variable Pay / Bonus"

    cmds = []

    def rect(x: float, y: float, w: float, h: float, fill_rgb=None, stroke_rgb=None, lw: float = 1.0):
        cmds.append(f"{lw:.2f} w")
        if fill_rgb and stroke_rgb:
            cmds.append(f"{fill_rgb[0]:.2f} {fill_rgb[1]:.2f} {fill_rgb[2]:.2f} rg")
            cmds.append(f"{stroke_rgb[0]:.2f} {stroke_rgb[1]:.2f} {stroke_rgb[2]:.2f} RG")
            cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} B")
        elif fill_rgb:
            cmds.append(f"{fill_rgb[0]:.2f} {fill_rgb[1]:.2f} {fill_rgb[2]:.2f} rg")
            cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} f")
        elif stroke_rgb:
            cmds.append(f"{stroke_rgb[0]:.2f} {stroke_rgb[1]:.2f} {stroke_rgb[2]:.2f} RG")
            cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} S")

    def line(x1: float, y1: float, x2: float, y2: float, rgb=(0.75, 0.78, 0.82), lw: float = 0.7):
        cmds.append(f"{lw:.2f} w")
        cmds.append(f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} RG")
        cmds.append(f"{x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def text(x: float, y: float, txt: str, font: str = "F1", size: int = 10, rgb=(0.1, 0.12, 0.16)):
        esc = _escape_pdf_text(txt)
        cmds.append("BT")
        cmds.append(f"/{font} {size} Tf")
        cmds.append(f"{rgb[0]:.2f} {rgb[1]:.2f} {rgb[2]:.2f} rg")
        cmds.append(f"1 0 0 1 {x:.2f} {y:.2f} Tm")
        cmds.append(f"({esc}) Tj")
        cmds.append("ET")

    # 1. Top Navy Banner (Company & Payslip Title)
    rect(40, 745, 515, 65, fill_rgb=(0.08, 0.18, 0.36))
    text(55, 783, payslip["company_name"].upper(), font="F2", size=15, rgb=(1, 1, 1))
    text(55, 765, f"OFFICIAL MONTHLY PAYSLIP  |  RUN: {payslip['run_id']}", font="F1", size=10, rgb=(0.82, 0.88, 0.96))
    text(395, 783, f"Pay Period: {payslip['period_start']}", font="F1", size=9, rgb=(0.9, 0.93, 1.0))
    text(395, 768, f"         to {payslip['period_end']}", font="F1", size=9, rgb=(0.9, 0.93, 1.0))
    text(395, 753, f"Payslip ID: {payslip['payroll_item_id']}", font="F1", size=8, rgb=(0.75, 0.82, 0.92))

    # 2. Employee & Attendance Metadata Box
    rect(40, 645, 515, 90, fill_rgb=(0.96, 0.97, 0.99), stroke_rgb=(0.80, 0.84, 0.90), lw=0.8)
    text(52, 718, "EMPLOYEE DETAILS", font="F2", size=9, rgb=(0.15, 0.28, 0.48))
    text(320, 718, "ATTENDANCE & PAYABLE DAYS", font="F2", size=9, rgb=(0.15, 0.28, 0.48))
    line(40, 712, 555, 712, rgb=(0.82, 0.85, 0.90))

    text(52, 697, f"Employee ID   : {emp['employee_id']}", font="F2", size=9)
    text(52, 682, f"Employee Name : {emp['full_name']}", font="F1", size=9)
    text(52, 667, f"Department    : {emp['department_name']} ({emp['department_id']})", font="F1", size=9)
    text(52, 652, f"Role / Type   : {emp['role_title']} ({emp['employment_type']})", font="F1", size=9)

    text(320, 697, f"Calendar Days : {att['calendar_days']}   |  Days Employed : {att['days_employed']}", font="F1", size=9)
    text(320, 682, f"Loss of Pay   : {att['lop_days']} days", font="F1", size=9)
    text(320, 667, f"Payable Days  : {att['payable_days']} days", font="F2", size=9)
    text(320, 652, f"OT Hours Paid : {att['overtime_hours_paid']} hrs  |  Fixed Gross: INR {fmt['monthly_fixed_gross']}", font="F1", size=9)

    # 3. Earnings & Deductions Side-by-Side Table
    rect(40, 612, 515, 22, fill_rgb=(0.18, 0.29, 0.47))
    text(52, 619, "EARNINGS", font="F2", size=10, rgb=(1, 1, 1))
    text(215, 619, "AMOUNT (INR)", font="F2", size=10, rgb=(1, 1, 1))
    text(308, 619, "DEDUCTIONS", font="F2", size=10, rgb=(1, 1, 1))
    text(465, 619, "AMOUNT (INR)", font="F2", size=10, rgb=(1, 1, 1))

    earnings_rows = [
        ("Basic Salary", fmt["basic"]),
        ("House Rent Allowance (HRA)", fmt["hra"]),
        ("Conveyance Allowance", fmt["conveyance"]),
        ("Medical Allowance", fmt["medical"]),
        ("Special Allowance", fmt["special_allowance"]),
        ("Earned Fixed Pay Subtotal", fmt["earned_fixed_pay"]),
        ("Overtime Pay", fmt["overtime_pay"]),
        (f"{var_label}", fmt["variable_pay"]),
    ]

    deductions_rows = [
        ("Provident Fund (PF - Employee)", fmt["pf_employee"]),
        ("ESI (Employee Contribution)", fmt["esi_employee"]),
        ("Professional Tax (PT)", fmt["professional_tax"]),
        ("Income Tax (TDS)", fmt["tds"]),
        ("Other Deductions / Loan Recovery", fmt["other_deductions"]),
        ("", ""),
        ("", ""),
        ("", ""),
    ]

    y = 594
    for i in range(len(earnings_rows)):
        if i % 2 == 1:
            rect(40, y - 5, 515, 18, fill_rgb=(0.97, 0.98, 0.99))
        e_label, e_val = earnings_rows[i]
        d_label, d_val = deductions_rows[i]
        e_font = "F2" if "Subtotal" in e_label else "F1"
        text(52, y, e_label, font=e_font, size=9)
        text(218, y, f"Rs. {e_val}", font=e_font, size=9)
        if d_label:
            text(308, y, d_label, font="F1", size=9)
            text(468, y, f"Rs. {d_val}", font="F1", size=9)
        y -= 19

    # Table Outer Border & Center Divider
    rect(40, 434, 515, 200, stroke_rgb=(0.75, 0.79, 0.85), lw=0.8)
    line(296, 434, 296, 634, rgb=(0.75, 0.79, 0.85), lw=0.8)

    # Gross Pay & Total Deductions Totals Bar
    rect(40, 434, 515, 24, fill_rgb=(0.90, 0.93, 0.97), stroke_rgb=(0.70, 0.75, 0.82), lw=0.8)
    text(52, 442, "GROSS EARNINGS (A)", font="F2", size=10, rgb=(0.08, 0.18, 0.36))
    text(205, 442, f"Rs. {fmt['gross_pay']}", font="F2", size=10, rgb=(0.08, 0.18, 0.36))
    text(308, 442, "TOTAL DEDUCTIONS (B)", font="F2", size=10, rgb=(0.55, 0.12, 0.12))
    text(458, 442, f"Rs. {fmt['total_deductions']}", font="F2", size=10, rgb=(0.55, 0.12, 0.12))

    # 4. Prominent NET PAY Callout Box (Most Visible Number on Payslip)
    rect(40, 355, 515, 65, fill_rgb=(0.06, 0.42, 0.26), stroke_rgb=(0.04, 0.32, 0.19), lw=1.5)
    text(58, 396, "NET PAYABLE (TAKE-HOME PAY = A - B)", font="F2", size=11, rgb=(0.85, 0.98, 0.90))
    text(58, 369, f"INR Rs. {fmt['net_pay']}", font="F2", size=22, rgb=(1, 1, 1))
    text(350, 376, f"Paid on: {payslip['pay_date']}", font="F1", size=10, rgb=(0.90, 1.0, 0.94))

    # 5. Employer Contributions & CTC Summary Section
    rect(40, 285, 515, 55, fill_rgb=(0.97, 0.97, 0.98), stroke_rgb=(0.82, 0.84, 0.88), lw=0.8)
    text(52, 324, "EMPLOYER CONTRIBUTIONS & TOTAL COST TO COMPANY (CTC)", font="F2", size=9, rgb=(0.2, 0.25, 0.35))
    text(52, 306, f"Employer PF : Rs. {fmt['pf_employer']}   |   Employer ESI : Rs. {fmt['esi_employer']}", font="F1", size=9)
    text(52, 292, f"Total Employer Cost (Gross + ER Contributions) : Rs. {fmt['employer_cost']}", font="F2", size=9)

    # 6. Footer & Audit Note
    text(40, 260, f"Calculation Note: {payslip['calculation_note']}", font="F1", size=8, rgb=(0.4, 0.44, 0.5))
    text(40, 245, "This is a system-generated payslip from LedgerForge Aura Workforce and does not require a physical signature.", font="F1", size=8, rgb=(0.4, 0.44, 0.5))

    content_stream = "\n".join(cmds).encode("latin-1", errors="replace")

    # Assemble standard PDF 1.4 binary structure
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
        f"6 0 obj\n<< /Length {len(content_stream)} >>\nstream\n".encode("latin-1") + content_stream + b"\nendstream\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)

