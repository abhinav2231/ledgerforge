"""Pure calculation engine for LedgerForge payroll calculations.

Implements gross-to-net calculations using Python Decimal and ROUND_HALF_UP:
- Days employed and Loss of Pay (LOP) calendar-day pro-ration
- Overtime pay (2x hourly rate based on 208 monthly hours, capped at 50h, eligible roles only)
- Provident Fund (PF) employee and employer contributions capped at INR 15,000 basic ceiling
- Employee State Insurance (ESI) (0.75% EE, 3.25% ER) for permanent employees earning <= INR 21,000 monthly fixed gross
- Professional Tax (PT) at INR 200 for gross pay >= INR 25,000
- New Tax Regime TDS with Section 87A rebate & marginal relief, 4% cess, and calendar-day base pro-ration
- Other deductions (loan recovery)
- Exact employer cost / CTC calculations
"""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional, Union

# Statutory & Engine Constants
PF_RATE = Decimal("0.12")
PF_WAGE_CEILING = Decimal("15000.00")

ESI_EE_RATE = Decimal("0.0075")
ESI_ER_RATE = Decimal("0.0325")
ESI_WAGE_LIMIT = Decimal("21000.00")

PT_THRESHOLD = Decimal("25000.00")
PT_AMOUNT = Decimal("200.00")

OT_MULTIPLIER = Decimal("2.0")
OT_MONTHLY_CAP_HOURS = Decimal("50.0")
WORKING_HOURS_PER_MONTH = Decimal("208.0")

STANDARD_DEDUCTION = Decimal("75000.00")
REBATE_THRESHOLD_TAXABLE = Decimal("1200000.00")
HEALTH_EDUCATION_CESS = Decimal("1.04")

TAX_SLABS = (
    (Decimal("400000.00"), Decimal("800000.00"), Decimal("0.05")),
    (Decimal("800000.00"), Decimal("1200000.00"), Decimal("0.10")),
    (Decimal("1200000.00"), Decimal("1600000.00"), Decimal("0.15")),
    (Decimal("1600000.00"), Decimal("2000000.00"), Decimal("0.20")),
    (Decimal("2000000.00"), Decimal("2400000.00"), Decimal("0.25")),
    (Decimal("2400000.00"), None, Decimal("0.30")),
)

DEFAULT_CALCULATION_NOTE = "LOP on calendar-day basis; OT 2x hourly (cap 50h)"


def to_decimal(val: Union[Decimal, float, int, str, None], default: str = "0.00") -> Decimal:
    """Safely convert any numeric value to Decimal."""
    if val is None or val == "":
        return Decimal(default)
    return Decimal(str(val))


def round_currency(val: Union[Decimal, float, int, str]) -> Decimal:
    """Round to 2 decimal places using ROUND_HALF_UP."""
    d = to_decimal(val)
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_days_employed(
    period_start: Union[date, str],
    period_end: Union[date, str],
    hire_date: Union[date, str],
    exit_date: Optional[Union[date, str]] = None,
) -> int:
    """Calculate the number of employed days within a pay period."""
    if isinstance(period_start, str):
        period_start = date.fromisoformat(period_start)
    if isinstance(period_end, str):
        period_end = date.fromisoformat(period_end)
    if isinstance(hire_date, str):
        hire_date = date.fromisoformat(hire_date)
    if isinstance(exit_date, str) and exit_date:
        exit_date = date.fromisoformat(exit_date)
    elif not exit_date:
        exit_date = None

    active_start = max(period_start, hire_date)
    active_end = min(period_end, exit_date) if exit_date else period_end

    if active_start > active_end:
        return 0

    return (active_end - active_start).days + 1


def compute_annual_tax(taxable_income: Decimal) -> Decimal:
    """Compute annual tax including slabs, Section 87A rebate & marginal relief, and 4% cess."""
    if taxable_income <= Decimal("0"):
        return Decimal("0.00")

    tax = Decimal("0.00")
    for low, high, rate in TAX_SLABS:
        if taxable_income > low:
            chunk = (
                taxable_income - low
                if high is None
                else min(taxable_income, high) - low
            )
            tax += chunk * rate

    # Section 87A Rebate & Marginal Relief
    if taxable_income <= REBATE_THRESHOLD_TAXABLE:
        tax = Decimal("0.00")
    else:
        marginal_ceiling = taxable_income - REBATE_THRESHOLD_TAXABLE
        if tax > marginal_ceiling:
            tax = marginal_ceiling

    return tax * HEALTH_EDUCATION_CESS


def compute_monthly_tds(
    monthly_fixed_gross: Decimal,
    variable_pay: Decimal,
    overtime_pay: Decimal,
    payable_days: Decimal,
    calendar_days: Decimal,
) -> Decimal:
    """Compute monthly TDS with pro-rated regular tax and marginal tax on variable/OT pay."""
    annual_gross = monthly_fixed_gross * Decimal("12")
    taxable_base = max(Decimal("0.00"), annual_gross - STANDARD_DEDUCTION)
    annual_tax_base = compute_annual_tax(taxable_base)

    if calendar_days > Decimal("0"):
        monthly_base_tds = round_currency(
            (annual_tax_base / Decimal("12")) * (payable_days / calendar_days)
        )
    else:
        monthly_base_tds = Decimal("0.00")

    extra_pay = variable_pay + overtime_pay
    if extra_pay > Decimal("0"):
        taxable_total = taxable_base + extra_pay
        annual_tax_total = compute_annual_tax(taxable_total)
        marginal_extra_tax = round_currency(annual_tax_total - annual_tax_base)
        monthly_total_tds = monthly_base_tds + marginal_extra_tax
    else:
        monthly_total_tds = monthly_base_tds

    return round_currency(monthly_total_tds)


def calculate_employee_month(
    monthly_components: Dict[str, Union[Decimal, float, int, str]],
    calendar_days: Union[int, Decimal, float, str],
    days_employed: Union[int, Decimal, float, str],
    lop_days: Union[float, Decimal, int, str] = 0.0,
    monthly_fixed_gross: Optional[Union[Decimal, float, int, str]] = None,
    overtime_hours: Union[float, Decimal, int, str] = 0.0,
    overtime_eligible: Union[bool, str] = False,
    variable_pay: Union[float, Decimal, int, str] = 0.0,
    variable_pay_type: Optional[str] = None,
    pf_applicable: Union[bool, str] = True,
    esi_applicable: Union[bool, str] = False,
    employment_type: str = "Permanent",
    other_deductions: Union[float, Decimal, int, str] = 0.0,
    calculation_note: str = DEFAULT_CALCULATION_NOTE,
    **extra_fields: Any,
) -> Dict[str, Any]:
    """Pure calculation engine for one employee-month pay calculation.

    Takes employee structure, attendance, additions, and statutory flags,
    and returns deterministic gross-to-net items rounded half-up to 2 decimals.
    """
    cal_days = to_decimal(calendar_days)
    emp_days = to_decimal(days_employed)
    lop = to_decimal(lop_days)
    pay_days = emp_days - lop

    # Fixed components (BASIC, HRA, CONV, MED, SPECIAL)
    m_basic = to_decimal(monthly_components.get("BASIC", "0.00"))
    m_hra = to_decimal(monthly_components.get("HRA", "0.00"))
    m_conv = to_decimal(monthly_components.get("CONV", "0.00"))
    m_med = to_decimal(monthly_components.get("MED", "0.00"))
    m_special = to_decimal(monthly_components.get("SPECIAL", "0.00"))

    if monthly_fixed_gross is not None:
        mfg = to_decimal(monthly_fixed_gross)
    else:
        mfg = m_basic + m_hra + m_conv + m_med + m_special

    # Pro-rate each fixed component on calendar-day basis
    if cal_days > Decimal("0"):
        basic_earned = round_currency(m_basic * pay_days / cal_days)
        hra_earned = round_currency(m_hra * pay_days / cal_days)
        conv_earned = round_currency(m_conv * pay_days / cal_days)
        med_earned = round_currency(m_med * pay_days / cal_days)
        special_earned = round_currency(m_special * pay_days / cal_days)
    else:
        basic_earned = Decimal("0.00")
        hra_earned = Decimal("0.00")
        conv_earned = Decimal("0.00")
        med_earned = Decimal("0.00")
        special_earned = Decimal("0.00")

    earned_fixed_pay = basic_earned + hra_earned + conv_earned + med_earned + special_earned

    # Overtime pay
    is_ot_eligible = overtime_eligible is True or str(overtime_eligible).strip().upper() == "Y"
    ot_hrs = to_decimal(overtime_hours)
    if is_ot_eligible and ot_hrs > Decimal("0"):
        capped_ot_hours = min(ot_hrs, OT_MONTHLY_CAP_HOURS)
        ot_pay = round_currency(
            capped_ot_hours * (mfg / WORKING_HOURS_PER_MONTH) * OT_MULTIPLIER
        )
        ot_hours_paid = capped_ot_hours
    else:
        ot_pay = Decimal("0.00")
        ot_hours_paid = Decimal("0.0")

    var_pay = round_currency(to_decimal(variable_pay))
    gross_pay = earned_fixed_pay + ot_pay + var_pay

    # Provident Fund (PF)
    is_pf_app = pf_applicable is True or str(pf_applicable).strip().upper() == "Y"
    if is_pf_app:
        pf_base = min(basic_earned, PF_WAGE_CEILING)
        pf_employee = round_currency(pf_base * PF_RATE)
        pf_employer = round_currency(pf_base * PF_RATE)
    else:
        pf_employee = Decimal("0.00")
        pf_employer = Decimal("0.00")

    # Employee State Insurance (ESI)
    # Applies to Permanent staff with monthly fixed gross <= 21,000
    is_permanent = employment_type == "Permanent"
    is_esi_app = is_permanent and (mfg <= ESI_WAGE_LIMIT)
    if is_esi_app:
        esi_employee = round_currency(gross_pay * ESI_EE_RATE)
        esi_employer = round_currency(gross_pay * ESI_ER_RATE)
    else:
        esi_employee = Decimal("0.00")
        esi_employer = Decimal("0.00")

    # Professional Tax (PT)
    if gross_pay >= PT_THRESHOLD:
        professional_tax = PT_AMOUNT
    else:
        professional_tax = Decimal("0.00")

    # Income Tax (TDS)
    tds = compute_monthly_tds(mfg, var_pay, ot_pay, pay_days, cal_days)

    # Other deductions (loan recovery)
    other_ded = round_currency(to_decimal(other_deductions))

    # Total Deductions & Net Pay
    total_deductions = round_currency(
        pf_employee + esi_employee + professional_tax + tds + other_ded
    )
    net_pay = round_currency(gross_pay - total_deductions)

    # Employer cost (CTC)
    employer_cost = round_currency(gross_pay + pf_employer + esi_employer)

    result = {
        "calendar_days": int(cal_days),
        "days_employed": int(emp_days),
        "lop_days": float(lop),
        "payable_days": float(pay_days),
        "monthly_fixed_gross": int(mfg) if mfg == mfg.to_integral() else float(mfg),
        "basic": float(basic_earned),
        "hra": float(hra_earned),
        "conveyance": float(conv_earned),
        "medical": float(med_earned),
        "special_allowance": float(special_earned),
        "earned_fixed_pay": float(earned_fixed_pay),
        "overtime_hours_paid": float(ot_hours_paid),
        "overtime_pay": float(ot_pay),
        "variable_pay": float(var_pay),
        "variable_pay_type": variable_pay_type,
        "gross_pay": float(gross_pay),
        "pf_employee": float(pf_employee),
        "esi_employee": float(esi_employee),
        "professional_tax": float(professional_tax),
        "tds": float(tds),
        "other_deductions": float(other_ded),
        "total_deductions": float(total_deductions),
        "net_pay": float(net_pay),
        "pf_employer": float(pf_employer),
        "esi_employer": float(esi_employer),
        "employer_cost": float(employer_cost),
        "calculation_note": calculation_note,
    }

    # Pass through any metadata fields (e.g. employee_id, run_id, period_start, etc.)
    for k, v in extra_fields.items():
        if k not in result:
            result[k] = v

    return result
