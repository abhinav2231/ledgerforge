"""Verification runner for LedgerForge Payroll Engine.

Executes calculate_employee_month() across all 7,340 records in payroll_items.csv,
exports my_payroll.csv, and runs the official Validation Vault validator.
"""

import os
import subprocess
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import pandas as pd
from app.services.payroll_engine import calculate_employee_month


def find_csv_dir() -> Path:
    """Locate 03_Data/csv folder."""
    env_dir = os.getenv("CSV_DATA_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)

    base = Path(__file__).resolve().parent.parent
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


def find_validation_vault_script() -> Path:
    """Locate verify_ledgerforge.py in 04_Validation_Vault."""
    base = Path(__file__).resolve().parent.parent
    candidates = [
        base / "04_Validation_Vault" / "verify_ledgerforge.py",
        base.parent / "04_Validation_Vault" / "verify_ledgerforge.py",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Could not find '04_Validation_Vault/verify_ledgerforge.py'.")


def run_payroll_verification():
    csv_dir = find_csv_dir()
    validator_path = find_validation_vault_script()
    root_dir = Path(__file__).resolve().parent.parent
    output_csv = root_dir / "my_payroll.csv"

    print(f"Loading data from: {csv_dir}")
    pi = pd.read_csv(csv_dir / "payroll_items.csv")
    emp = pd.read_csv(csv_dir / "employees.csv")
    roles = pd.read_csv(csv_dir / "roles.csv")
    ss = pd.read_csv(csv_dir / "salary_structures.csv")

    print(f"Loaded {len(pi)} payroll records to calculate.")

    # Merge employee attributes (employment_type, pf_applicable, esi_applicable)
    df = pi.merge(
        emp[["employee_id", "employment_type", "pf_applicable", "esi_applicable"]],
        on="employee_id",
        how="left",
    )
    # Merge role attributes (overtime_eligible)
    df = df.merge(roles[["role_id", "overtime_eligible"]], on="role_id", how="left")

    # Index salary structures by employee_id for fast lookup
    ss_by_emp = defaultdict(list)
    for r in ss.to_dict("records"):
        ss_by_emp[r["employee_id"]].append(r)

    results = []
    mismatches = 0

    for idx, row in df.iterrows():
        emp_id = row["employee_id"]
        p_start = str(row["period_start"])
        p_end = str(row["period_end"])

        # Fetch active components
        active_structures = [
            s
            for s in ss_by_emp[emp_id]
            if str(s["effective_from"]) <= p_end
            and (pd.isna(s["effective_to"]) or str(s["effective_to"]) >= p_start)
        ]
        monthly_components = {
            s["component_id"]: Decimal(str(s["monthly_amount"]))
            for s in active_structures
        }

        calc = calculate_employee_month(
            monthly_components=monthly_components,
            calendar_days=row["calendar_days"],
            days_employed=row["days_employed"],
            lop_days=row["lop_days"],
            monthly_fixed_gross=row["monthly_fixed_gross"],
            overtime_hours=row["overtime_hours_paid"],
            overtime_eligible=row["overtime_eligible"],
            variable_pay=row["variable_pay"],
            variable_pay_type=row["variable_pay_type"] if pd.notna(row["variable_pay_type"]) else None,
            pf_applicable=row["pf_applicable"],
            esi_applicable=row["esi_applicable"],
            employment_type=row["employment_type"],
            other_deductions=row["other_deductions"],
            payroll_item_id=row["payroll_item_id"],
            run_id=row["run_id"],
            employee_id=emp_id,
        )

        results.append(
            {
                "payroll_item_id": row["payroll_item_id"],
                "run_id": row["run_id"],
                "employee_id": emp_id,
                "gross_pay": calc["gross_pay"],
                "total_deductions": calc["total_deductions"],
                "net_pay": calc["net_pay"],
                "earned_fixed_pay": calc["earned_fixed_pay"],
                "overtime_pay": calc["overtime_pay"],
                "variable_pay": calc["variable_pay"],
                "pf_employee": calc["pf_employee"],
                "esi_employee": calc["esi_employee"],
                "professional_tax": calc["professional_tax"],
                "tds": calc["tds"],
                "other_deductions": calc["other_deductions"],
                "pf_employer": calc["pf_employer"],
                "esi_employer": calc["esi_employer"],
                "employer_cost": calc["employer_cost"],
            }
        )

        # Quick verification against expected
        if (
            abs(calc["gross_pay"] - row["gross_pay"]) > 0.01
            or abs(calc["total_deductions"] - row["total_deductions"]) > 0.01
            or abs(calc["net_pay"] - row["net_pay"]) > 0.01
        ):
            mismatches += 1

    out_df = pd.DataFrame(results)
    out_df.to_csv(output_csv, index=False)
    print(f"Generated {len(out_df)} rows saved to '{output_csv}'.")
    print(f"Pre-check exact match count: {len(out_df) - mismatches} / {len(out_df)} ({100 * (len(out_df) - mismatches) / len(out_df):.2f}%)")

    # Now execute official verify_ledgerforge.py
    cmd = [sys.executable, str(validator_path), "payroll", str(output_csv)]
    print("\n" + "=" * 60)
    print(f"RUNNING OFFICIAL VALIDATOR: {' '.join(cmd)}")
    print("=" * 60)
    res = subprocess.run(cmd, capture_output=True, text=True)
    print(res.stdout)
    if res.stderr:
        print("STDERR:\n", res.stderr)

    return res.returncode == 0


if __name__ == "__main__":
    success = run_payroll_verification()
    sys.exit(0 if success else 1)
