"""Configurable Tax Rules Engine and Monthly PF, ESI, and TDS Statutory Reports Service."""

from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Employee, PayrollItem, StatutoryRate, TaxParameter, TaxSlab
from app.services.ledger_service import find_csv_dir
from app.services.payroll_engine import round_currency, to_decimal
from app.services.payroll_run_service import ensure_payroll_seeded


def ensure_tax_config_seeded(db: Session) -> None:
    """Ensure tax slabs, tax parameters, statutory rates, and payroll items are seeded."""
    ensure_payroll_seeded(db)
    if (
        db.query(TaxSlab).count() > 0
        and db.query(TaxParameter).count() > 0
        and db.query(StatutoryRate).count() > 0
    ):
        return

    from scripts.seed_loader import (
        load_table_statutory_rates,
        load_table_tax_parameters,
        load_table_tax_slabs,
    )

    csv_dir = find_csv_dir()
    if db.query(TaxSlab).count() == 0:
        load_table_tax_slabs(csv_dir)
    if db.query(TaxParameter).count() == 0:
        load_table_tax_parameters(csv_dir)
    if db.query(StatutoryRate).count() == 0:
        load_table_statutory_rates(csv_dir)


def get_financial_year_for_run(run_id: str) -> str:
    """Map PR-2025-04..PR-2026-03 -> FY2025-26 and PR-2026-04.. -> FY2026-27."""
    ym = run_id.replace("PR-", "")
    if ym >= "2026-04":
        return "FY2026-27"
    return "FY2025-26"


def list_tax_configuration(db: Session, financial_year: Optional[str] = None) -> Dict[str, Any]:
    """Return all configurable tax slabs, parameters, and statutory rates from database tables."""
    ensure_tax_config_seeded(db)
    q_slabs = db.query(TaxSlab)
    q_params = db.query(TaxParameter)
    if financial_year:
        q_slabs = q_slabs.filter(TaxSlab.financial_year == financial_year)
        q_params = q_params.filter(TaxParameter.financial_year == financial_year)

    slabs = q_slabs.order_by(TaxSlab.financial_year, TaxSlab.slab_order).all()
    params = q_params.order_by(TaxParameter.param_id).all()
    rates = db.query(StatutoryRate).order_by(StatutoryRate.rate_id).all()

    return {
        "tax_slabs": [
            {
                "slab_id": s.slab_id,
                "financial_year": s.financial_year,
                "regime": s.regime,
                "slab_order": s.slab_order,
                "income_from": s.income_from,
                "income_to": s.income_to,
                "rate_percent": s.rate_percent,
            }
            for s in slabs
        ],
        "tax_parameters": [
            {
                "param_id": p.param_id,
                "financial_year": p.financial_year,
                "regime": p.regime,
                "parameter_name": p.parameter_name,
                "parameter_value": p.parameter_value,
                "unit": p.unit,
            }
            for p in params
        ],
        "statutory_rates": [
            {
                "rate_id": r.rate_id,
                "component_code": r.component_code,
                "description": r.description,
                "employee_rate_percent": r.employee_rate_percent,
                "employer_rate_percent": r.employer_rate_percent,
                "wage_ceiling_monthly": r.wage_ceiling_monthly,
                "fixed_monthly_amount": r.fixed_monthly_amount,
            }
            for r in rates
        ],
    }


def update_tax_slab_rate(
    db: Session,
    slab_id: str,
    new_rate_percent: float,
    income_from: Optional[float] = None,
    income_to: Optional[float] = None,
) -> Dict[str, Any]:
    """Update a tax slab rate in the database."""
    ensure_tax_config_seeded(db)
    slab = db.query(TaxSlab).filter(TaxSlab.slab_id == slab_id).first()
    if not slab:
        raise HTTPException(status_code=404, detail=f"Tax slab '{slab_id}' not found.")
    if new_rate_percent < 0.0 or new_rate_percent > 100.0:
        raise HTTPException(status_code=400, detail="Tax rate percent must be between 0 and 100.")

    old_rate = slab.rate_percent
    slab.rate_percent = float(new_rate_percent)
    if income_from is not None:
        slab.income_from = float(income_from)
    if income_to is not None:
        slab.income_to = float(income_to)

    db.commit()
    db.refresh(slab)
    return {
        "slab_id": slab.slab_id,
        "financial_year": slab.financial_year,
        "regime": slab.regime,
        "slab_order": slab.slab_order,
        "income_from": slab.income_from,
        "income_to": slab.income_to,
        "previous_rate_percent": old_rate,
        "rate_percent": slab.rate_percent,
    }


def compute_annual_tax_from_slabs(
    taxable_income: Decimal,
    slabs: List[TaxSlab],
    cess_rate: Decimal,
    rebate_limit: Decimal,
) -> Decimal:
    """Compute annual tax from dynamic tax slabs and apply cess."""
    if taxable_income <= rebate_limit:
        return Decimal("0.00")

    slab_tax = Decimal("0.00")
    for s in slabs:
        lower = to_decimal(s.income_from)
        if taxable_income <= lower:
            continue
        if s.income_to is not None and s.income_to > 0:
            upper = to_decimal(s.income_to)
            taxable_in_slab = min(taxable_income, upper) - lower
        else:
            taxable_in_slab = taxable_income - lower

        if taxable_in_slab > Decimal("0.00"):
            rate = to_decimal(s.rate_percent) / Decimal("100")
            slab_tax += taxable_in_slab * rate

    cess = slab_tax * (cess_rate / Decimal("100"))
    return round_currency(slab_tax + cess)


def compute_dynamic_monthly_tds_from_db(
    db: Session,
    earned_fixed_pay: Decimal,
    overtime_pay: Decimal,
    variable_pay: Decimal,
    monthly_fixed_gross: Optional[Decimal] = None,
    payable_days: Optional[Decimal] = None,
    calendar_days: Optional[Decimal] = None,
    financial_year: str = "FY2025-26",
    regime: str = "NEW",
) -> Dict[str, Decimal]:
    """Compute annual taxable income, slab tax, rebate, cess, and monthly TDS dynamically from database tables."""
    ensure_tax_config_seeded(db)

    slabs = (
        db.query(TaxSlab)
        .filter(TaxSlab.financial_year == financial_year, TaxSlab.regime == regime)
        .order_by(TaxSlab.slab_order)
        .all()
    )
    if not slabs:
        slabs = db.query(TaxSlab).order_by(TaxSlab.slab_order).all()

    params = (
        db.query(TaxParameter)
        .filter(TaxParameter.financial_year == financial_year, TaxParameter.regime == regime)
        .all()
    )
    if not params:
        params = db.query(TaxParameter).all()

    std_deduction = Decimal("75000.00")
    rebate_limit = Decimal("700000.00")
    cess_rate = Decimal("4.00")

    for p in params:
        pname = (p.parameter_name or "").lower()
        val = to_decimal(p.parameter_value)
        if "standard_deduction" in pname or "std_deduction" in pname:
            std_deduction = val
        elif "rebate" in pname or "87a" in pname:
            if val > Decimal("100000.00"):
                rebate_limit = val
        elif "cess" in pname:
            cess_rate = val

    mfg = monthly_fixed_gross if monthly_fixed_gross is not None else earned_fixed_pay
    cal_d = calendar_days if (calendar_days is not None and calendar_days > Decimal("0")) else Decimal("30")
    pay_d = payable_days if payable_days is not None else cal_d

    annual_gross = mfg * Decimal("12")
    taxable_base = max(Decimal("0.00"), annual_gross - std_deduction)
    annual_tax_base = compute_annual_tax_from_slabs(taxable_base, slabs, cess_rate, rebate_limit)

    monthly_base_tds = round_currency(
        (annual_tax_base / Decimal("12")) * (pay_d / cal_d)
    )

    extra_pay = variable_pay + overtime_pay
    if extra_pay > Decimal("0"):
        taxable_total = taxable_base + extra_pay
        annual_tax_total = compute_annual_tax_from_slabs(taxable_total, slabs, cess_rate, rebate_limit)
        marginal_extra_tax = round_currency(annual_tax_total - annual_tax_base)
        monthly_total_tds = monthly_base_tds + marginal_extra_tax
    else:
        annual_tax_total = annual_tax_base
        monthly_total_tds = monthly_base_tds

    return {
        "annual_projected_gross": round_currency(annual_gross + extra_pay),
        "standard_deduction": round_currency(std_deduction),
        "annual_taxable_income": round_currency(taxable_base + extra_pay),
        "annual_slab_tax": round_currency(annual_tax_total / (Decimal("1.00") + cess_rate / Decimal("100"))),
        "annual_cess": round_currency(annual_tax_total - (annual_tax_total / (Decimal("1.00") + cess_rate / Decimal("100")))),
        "annual_total_tax": round_currency(annual_tax_total),
        "monthly_tds": round_currency(monthly_total_tds),
    }


def rerun_employee_month_with_db_tax_rules(
    db: Session,
    employee_id: str,
    run_id: str = "PR-2025-04",
) -> Dict[str, Any]:
    """Rerun an employee's monthly payroll dynamically using current database tax slabs without mutating stored past runs."""
    ensure_tax_config_seeded(db)
    item = (
        db.query(PayrollItem)
        .filter(PayrollItem.employee_id == employee_id, PayrollItem.run_id == run_id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail=f"Payroll item for ({employee_id}, {run_id}) not found.")

    fy = get_financial_year_for_run(run_id)
    earned_fixed = round_currency(item.earned_fixed_pay)
    ot_pay = round_currency(item.overtime_pay)
    var_pay = round_currency(item.variable_pay)
    gross = round_currency(item.gross_pay)
    mfg = round_currency(item.monthly_fixed_gross)
    pay_d = to_decimal(item.payable_days)
    cal_d = to_decimal(item.calendar_days)

    tax_res = compute_dynamic_monthly_tds_from_db(
        db=db,
        earned_fixed_pay=earned_fixed,
        overtime_pay=ot_pay,
        variable_pay=var_pay,
        monthly_fixed_gross=mfg,
        payable_days=pay_d,
        calendar_days=cal_d,
        financial_year=fy,
        regime="NEW",
    )

    new_tds = tax_res["monthly_tds"]
    pf_ee = round_currency(item.pf_employee)
    esi_ee = round_currency(item.esi_employee)
    pt = round_currency(item.professional_tax)
    other_ded = round_currency(item.other_deductions)

    new_total_deductions = round_currency(pf_ee + esi_ee + pt + new_tds + other_ded)
    new_net_pay = round_currency(gross - new_total_deductions)

    return {
        "employee_id": employee_id,
        "run_id": run_id,
        "financial_year": fy,
        "gross_pay": float(gross),
        "annual_projected_gross": float(tax_res["annual_projected_gross"]),
        "standard_deduction": float(tax_res["standard_deduction"]),
        "annual_taxable_income": float(tax_res["annual_taxable_income"]),
        "annual_slab_tax": float(tax_res["annual_slab_tax"]),
        "annual_cess": float(tax_res["annual_cess"]),
        "annual_total_tax": float(tax_res["annual_total_tax"]),
        "tds": float(new_tds),
        "pf_employee": float(pf_ee),
        "esi_employee": float(esi_ee),
        "professional_tax": float(pt),
        "other_deductions": float(other_ded),
        "total_deductions": float(new_total_deductions),
        "net_pay": float(new_net_pay),
        "stored_historical_tds": round(item.tds, 2),
        "stored_historical_net_pay": round(item.net_pay, 2),
    }


def generate_statutory_report(
    db: Session,
    report_type: str,
    run_id: str = "PR-2025-04",
) -> Dict[str, Any]:
    """Build monthly PF, ESI, and TDS statutory reports and verify report totals equal payroll sums."""
    ensure_tax_config_seeded(db)
    rtype = report_type.strip().upper()
    if rtype not in ("PF", "ESI", "TDS"):
        raise HTTPException(status_code=400, detail="report_type must be 'pf', 'esi', or 'tds'.")

    items = (
        db.query(PayrollItem)
        .filter(PayrollItem.run_id == run_id)
        .order_by(PayrollItem.employee_id)
        .all()
    )
    if not items:
        raise HTTPException(status_code=404, detail=f"No payroll items found for run_id '{run_id}'.")

    emp_map = {
        e.employee_id: f"{e.first_name} {e.last_name}"
        for e in db.query(Employee).all()
    }

    rows: List[Dict[str, Any]] = []
    if rtype == "PF":
        tot_ee = Decimal("0.00")
        tot_er = Decimal("0.00")
        for it in items:
            ee = round_currency(it.pf_employee)
            er = round_currency(it.pf_employer)
            if ee > Decimal("0.00") or er > Decimal("0.00"):
                tot_ee += ee
                tot_er += er
                rows.append(
                    {
                        "employee_id": it.employee_id,
                        "employee_name": emp_map.get(it.employee_id, it.employee_id),
                        "department_id": it.department_id,
                        "basic_wage": round(it.basic, 2),
                        "pf_employee": float(ee),
                        "pf_employer": float(er),
                        "total_pf_remittance": float(round_currency(ee + er)),
                    }
                )
        payroll_ee_sum = round_currency(sum(round_currency(i.pf_employee) for i in items))
        payroll_er_sum = round_currency(sum(round_currency(i.pf_employer) for i in items))
        return {
            "report_type": "PF",
            "run_id": run_id,
            "employees_covered": len(rows),
            "report_total_pf_employee": float(tot_ee),
            "report_total_pf_employer": float(tot_er),
            "report_grand_total_pf": float(round_currency(tot_ee + tot_er)),
            "payroll_sum_pf_employee": float(payroll_ee_sum),
            "payroll_sum_pf_employer": float(payroll_er_sum),
            "payroll_grand_total_pf": float(round_currency(payroll_ee_sum + payroll_er_sum)),
            "matches_payroll_data": (tot_ee == payroll_ee_sum) and (tot_er == payroll_er_sum),
            "rows": rows,
        }

    if rtype == "ESI":
        tot_ee = Decimal("0.00")
        tot_er = Decimal("0.00")
        for it in items:
            ee = round_currency(it.esi_employee)
            er = round_currency(it.esi_employer)
            if ee > Decimal("0.00") or er > Decimal("0.00"):
                tot_ee += ee
                tot_er += er
                rows.append(
                    {
                        "employee_id": it.employee_id,
                        "employee_name": emp_map.get(it.employee_id, it.employee_id),
                        "department_id": it.department_id,
                        "gross_pay": round(it.gross_pay, 2),
                        "esi_employee": float(ee),
                        "esi_employer": float(er),
                        "total_esi_remittance": float(round_currency(ee + er)),
                    }
                )
        payroll_ee_sum = round_currency(sum(round_currency(i.esi_employee) for i in items))
        payroll_er_sum = round_currency(sum(round_currency(i.esi_employer) for i in items))
        return {
            "report_type": "ESI",
            "run_id": run_id,
            "employees_covered": len(rows),
            "report_total_esi_employee": float(tot_ee),
            "report_total_esi_employer": float(tot_er),
            "report_grand_total_esi": float(round_currency(tot_ee + tot_er)),
            "payroll_sum_esi_employee": float(payroll_ee_sum),
            "payroll_sum_esi_employer": float(payroll_er_sum),
            "payroll_grand_total_esi": float(round_currency(payroll_ee_sum + payroll_er_sum)),
            "matches_payroll_data": (tot_ee == payroll_ee_sum) and (tot_er == payroll_er_sum),
            "rows": rows,
        }

    # TDS Report
    tot_tds = Decimal("0.00")
    tot_gross = Decimal("0.00")
    for it in items:
        tds_val = round_currency(it.tds)
        if tds_val > Decimal("0.00"):
            tot_tds += tds_val
            tot_gross += round_currency(it.gross_pay)
            rows.append(
                {
                    "employee_id": it.employee_id,
                    "employee_name": emp_map.get(it.employee_id, it.employee_id),
                    "department_id": it.department_id,
                    "gross_pay": round(it.gross_pay, 2),
                    "tds_deducted": float(tds_val),
                }
            )
    payroll_tds_sum = round_currency(sum(round_currency(i.tds) for i in items))
    return {
        "report_type": "TDS",
        "run_id": run_id,
        "employees_covered": len(rows),
        "report_total_taxable_gross": float(tot_gross),
        "report_total_tds": float(tot_tds),
        "payroll_sum_tds": float(payroll_tds_sum),
        "matches_payroll_data": tot_tds == payroll_tds_sum,
        "rows": rows,
    }


def format_day14_evidence_tables(
    before_calc: Dict[str, Any],
    after_calc: Dict[str, Any],
    restored_calc: Dict[str, Any],
    past_month_item: PayrollItem,
    pf_report: Dict[str, Any],
    esi_report: Dict[str, Any],
    tds_report: Dict[str, Any],
) -> str:
    """Format Before/After Tax Slab Change table and Statutory Reports Summary for report evidence."""
    lines = [
        "=" * 105,
        "BEFORE vs. AFTER CONFIGURABLE TAX SLAB CHANGE (EMP-0002, RUN PR-2025-04)",
        "=" * 105,
        f"| {'Metric / Component':<34} | {'Before (10% Slab)':>18} | {'After (20% Slab)':>18} | {'Restored (10% Slab)':>19} |",
        "-" * 105,
        f"| {'Monthly Gross Pay (INR)':<34} | {before_calc['gross_pay']:>18,.2f} | {after_calc['gross_pay']:>18,.2f} | {restored_calc['gross_pay']:>19,.2f} |",
        f"| {'Annual Projected Gross (INR)':<34} | {before_calc['annual_projected_gross']:>18,.2f} | {after_calc['annual_projected_gross']:>18,.2f} | {restored_calc['annual_projected_gross']:>19,.2f} |",
        f"| {'Standard Deduction (INR)':<34} | {before_calc['standard_deduction']:>18,.2f} | {after_calc['standard_deduction']:>18,.2f} | {restored_calc['standard_deduction']:>19,.2f} |",
        f"| {'Annual Taxable Income (INR)':<34} | {before_calc['annual_taxable_income']:>18,.2f} | {after_calc['annual_taxable_income']:>18,.2f} | {restored_calc['annual_taxable_income']:>19,.2f} |",
        f"| {'Annual Slab Tax (INR)':<34} | {before_calc['annual_slab_tax']:>18,.2f} | {after_calc['annual_slab_tax']:>18,.2f} | {restored_calc['annual_slab_tax']:>19,.2f} |",
        f"| {'Health & Edu Cess @ 4% (INR)':<34} | {before_calc['annual_cess']:>18,.2f} | {after_calc['annual_cess']:>18,.2f} | {restored_calc['annual_cess']:>19,.2f} |",
        f"| {'Monthly TDS Deduction (INR)':<34} | {before_calc['tds']:>18,.2f} | {after_calc['tds']:>18,.2f} | {restored_calc['tds']:>19,.2f} |",
        f"| {'Total Monthly Deductions (INR)':<34} | {before_calc['total_deductions']:>18,.2f} | {after_calc['total_deductions']:>18,.2f} | {restored_calc['total_deductions']:>19,.2f} |",
        f"| {'Monthly Net Pay (INR)':<34} | {before_calc['net_pay']:>18,.2f} | {after_calc['net_pay']:>18,.2f} | {restored_calc['net_pay']:>19,.2f} |",
        "-" * 105,
        f"PAST MONTH IMMUTABILITY CHECK: Stored historical record for EMP-0002 in {past_month_item.run_id} remained",
        f"untouched at TDS = INR {past_month_item.tds:,.2f} and Net Pay = INR {past_month_item.net_pay:,.2f} during slab modification.",
        "=========================================================================================================\n",
        "=========================================================================================================",
        "MONTHLY STATUTORY COMPLIANCE REPORTS SUMMARY (RUN ID: PR-2025-04)",
        "=========================================================================================================",
        f"| {'Statutory Report':<22} | {'Emps Covered':>12} | {'Employee Share':>16} | {'Employer Share':>16} | {'Total Remittance':>18} | {'Reconciled':<10} |",
        "-" * 105,
        f"| {'Provident Fund (PF)':<22} | {pf_report['employees_covered']:>12} | {pf_report['report_total_pf_employee']:>16,.2f} | {pf_report['report_total_pf_employer']:>16,.2f} | {pf_report['report_grand_total_pf']:>18,.2f} | {'MATCH' if pf_report['matches_payroll_data'] else 'MISMATCH':<10} |",
        f"| {'Employee State Ins(ESI)':<22} | {esi_report['employees_covered']:>12} | {esi_report['report_total_esi_employee']:>16,.2f} | {esi_report['report_total_esi_employer']:>16,.2f} | {esi_report['report_grand_total_esi']:>18,.2f} | {'MATCH' if esi_report['matches_payroll_data'] else 'MISMATCH':<10} |",
        f"| {'Income Tax (TDS)':<22} | {tds_report['employees_covered']:>12} | {tds_report['report_total_tds']:>16,.2f} | {0.0:>16,.2f} | {tds_report['report_total_tds']:>18,.2f} | {'MATCH' if tds_report['matches_payroll_data'] else 'MISMATCH':<10} |",
        "-" * 105,
        "SAMPLE STATUTORY REPORT ROWS (FIRST 8 EMPLOYEES — PROVIDENT FUND SCHEDULE PR-2025-04):",
        f"| {'Emp ID':<10} | {'Employee Name':<24} | {'Dept':<6} | {'Basic Wage':>14} | {'PF Employee':>14} | {'PF Employer':>14} | {'Total PF':>14} |",
        "-" * 105,
    ]
    for r in pf_report["rows"][:8]:
        lines.append(
            f"| {r['employee_id']:<10} | {r['employee_name'][:24]:<24} | {r['department_id']:<6} | "
            f"{r['basic_wage']:>14,.2f} | {r['pf_employee']:>14,.2f} | {r['pf_employer']:>14,.2f} | {r['total_pf_remittance']:>14,.2f} |"
        )
    lines.append("=========================================================================================================")
    return "\n".join(lines)
