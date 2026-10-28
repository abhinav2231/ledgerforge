"""Unit tests for LedgerForge pure payroll calculation engine (LF-07).

Tests cover all plain-English payroll rules, statutory rates, threshold boundaries,
rounding precision proofs, and ground-truth hand-checked items from payroll_items.csv.
"""

from decimal import Decimal
import pytest

from app.services.payroll_engine import (
    calculate_employee_month,
    calculate_days_employed,
    compute_annual_tax,
    compute_monthly_tds,
    round_currency,
    to_decimal,
)


def test_float_vs_decimal_precision():
    """Prove Python float precision failure vs Decimal exactness (0.1 + 0.2 != 0.3)."""
    # Float precision drift
    assert 0.1 + 0.2 != 0.3
    assert f"{0.1 + 0.2:.17f}" == "0.30000000000000004"

    # Decimal exactness
    d1 = Decimal("0.1")
    d2 = Decimal("0.2")
    assert d1 + d2 == Decimal("0.3")

    # Rounding consistency
    val = Decimal("1134.685")
    assert round_currency(val) == Decimal("1134.69")


def test_lop_calendar_day_proration():
    """Verify component-level calendar-day pro-ration with 0.5 LOP days (EMP-0011 in PR-2025-04)."""
    monthly_comps = {
        "BASIC": Decimal("9616"),
        "HRA": Decimal("4808"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("6767"),
    }
    # 30 calendar days, 30 days employed, 0.5 LOP -> 29.5 payable days
    res = calculate_employee_month(
        monthly_components=monthly_comps,
        calendar_days=30,
        days_employed=30,
        lop_days=0.5,
        monthly_fixed_gross=24041,
        overtime_hours=0,
        overtime_eligible="N",
        variable_pay=0,
        pf_applicable="Y",
        esi_applicable="N",
        employment_type="Permanent",
    )

    assert res["payable_days"] == 29.5
    assert res["basic"] == 9455.73  # round(9616 * 29.5 / 30, 2)
    assert res["hra"] == 4727.87    # round(4808 * 29.5 / 30, 2)
    assert res["conveyance"] == 1573.33  # round(1600 * 29.5 / 30, 2)
    assert res["medical"] == 1229.17     # round(1250 * 29.5 / 30, 2)
    assert res["special_allowance"] == 6654.22  # round(6767 * 29.5 / 30, 2)
    assert res["earned_fixed_pay"] == 23640.32


def test_overtime_pay_and_50_hour_cap():
    """Verify overtime 2x hourly calculation, 50-hour cap, and role eligibility."""
    monthly_comps = {"BASIC": Decimal("10000"), "SPECIAL": Decimal("14041")}
    mfg = Decimal("24041")

    # 1. Eligible role with 1.5 OT hours: round(1.5 * (24041 / 208) * 2.0, 2) = 346.75
    res1 = calculate_employee_month(
        monthly_components=monthly_comps,
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=mfg,
        overtime_hours=1.5,
        overtime_eligible="Y",
    )
    assert res1["overtime_hours_paid"] == 1.5
    assert res1["overtime_pay"] == 346.75

    # 2. Ineligible role: 10.0 OT hours should yield 0 pay and 0 hours paid
    res2 = calculate_employee_month(
        monthly_components=monthly_comps,
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=mfg,
        overtime_hours=10.0,
        overtime_eligible="N",
    )
    assert res2["overtime_hours_paid"] == 0.0
    assert res2["overtime_pay"] == 0.00

    # 3. Hour cap: 65.0 hours should be capped at 50.0 hours
    # 50.0 * (24041 / 208) * 2.0 = 11558.17307... -> 11558.17
    res3 = calculate_employee_month(
        monthly_components=monthly_comps,
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=mfg,
        overtime_hours=65.0,
        overtime_eligible=True,
    )
    assert res3["overtime_hours_paid"] == 50.0
    assert res3["overtime_pay"] == 11558.17


def test_pf_wage_ceiling_and_calculation():
    """Verify PF 12% calculation with INR 15,000 wage ceiling and applicability flags."""
    # Case A: Basic > 15,000 -> Capped at 15,000 * 12% = 1,800.00
    res_high = calculate_employee_month(
        monthly_components={"BASIC": Decimal("57784")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=144460,
        pf_applicable="Y",
    )
    assert res_high["pf_employee"] == 1800.00
    assert res_high["pf_employer"] == 1800.00

    # Case B: Basic < 15,000 (e.g. 9,455.73) -> 9455.73 * 12% = 1,134.6876 -> 1,134.69
    res_low = calculate_employee_month(
        monthly_components={"BASIC": Decimal("9616")},
        calendar_days=30,
        days_employed=30,
        lop_days=0.5,
        monthly_fixed_gross=24041,
        pf_applicable=True,
    )
    assert res_low["basic"] == 9455.73
    assert res_low["pf_employee"] == 1134.69
    assert res_low["pf_employer"] == 1134.69

    # Case C: pf_applicable == 'N'
    res_none = calculate_employee_month(
        monthly_components={"BASIC": Decimal("57784")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=144460,
        pf_applicable="N",
    )
    assert res_none["pf_employee"] == 0.00
    assert res_none["pf_employer"] == 0.00


def test_esi_eligibility_threshold_and_rates():
    """Verify ESI (0.75% EE, 3.25% ER) applicability threshold (<= 21,000) and contract exclusion."""
    # Case A: Permanent employee with monthly_fixed_gross <= 21,000 (EMP-0131: mfg=19,383, gross=31,527.20)
    res_eligible = calculate_employee_month(
        monthly_components={"BASIC": Decimal("7753"), "SPECIAL": Decimal("11630")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=19383,
        variable_pay=Decimal("10466.82"),
        overtime_hours=9.0,
        overtime_eligible="Y",
        employment_type="Permanent",
    )
    assert res_eligible["gross_pay"] == 31527.20
    assert res_eligible["esi_employee"] == 236.45  # round(31527.20 * 0.0075, 2)
    assert res_eligible["esi_employer"] == 1024.63  # round(31527.20 * 0.0325, 2)

    # Case B: Permanent employee with monthly_fixed_gross > 21,000 (e.g. 21,001 or 24,041)
    res_ineligible_salary = calculate_employee_month(
        monthly_components={"BASIC": Decimal("10000"), "SPECIAL": Decimal("14041")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=24041,
        employment_type="Permanent",
    )
    assert res_ineligible_salary["esi_employee"] == 0.00
    assert res_ineligible_salary["esi_employer"] == 0.00

    # Case C: Fixed-Term Contract employee with monthly_fixed_gross <= 21,000
    res_contract = calculate_employee_month(
        monthly_components={"BASIC": Decimal("7000"), "SPECIAL": Decimal("11241")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=18241,
        employment_type="Fixed-Term Contract",
    )
    assert res_contract["esi_employee"] == 0.00
    assert res_contract["esi_employer"] == 0.00


def test_professional_tax_threshold():
    """Verify PT of INR 200 applied when Gross Pay >= 25,000, else 0."""
    monthly_comps = {"BASIC": Decimal("15000"), "SPECIAL": Decimal("10000")}

    # Exactly 25,000
    res_exact = calculate_employee_month(
        monthly_components=monthly_comps,
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=25000,
    )
    assert res_exact["gross_pay"] == 25000.00
    assert res_exact["professional_tax"] == 200.00

    # Below 25,000 (e.g. 24,041 with 0 OT/var)
    res_below = calculate_employee_month(
        monthly_components={"BASIC": Decimal("10000"), "SPECIAL": Decimal("14041")},
        calendar_days=30,
        days_employed=30,
        lop_days=0,
        monthly_fixed_gross=24041,
    )
    assert res_below["gross_pay"] == 24041.00
    assert res_below["professional_tax"] == 0.00


def test_income_tax_tds_slabs_rebate_and_marginal_relief():
    """Verify New Tax Regime slabs, Section 87A rebate & marginal relief, 4% cess, and pro-ration."""
    # 1. Taxable income <= 12,00,000 -> Tax is 0 (Section 87A rebate)
    tax_12l = compute_annual_tax(Decimal("1200000.00"))
    assert tax_12l == Decimal("0.00")

    # 2. Marginal relief zone: Taxable income = 1,252,608 (EMP-0146, mfg 110,634)
    # Slab tax without relief = 67,891.20
    # Marginal ceiling = 1,252,608 - 1,200,000 = 52,608.00
    # Relieved tax with 4% cess = 52,608 * 1.04 = 54,712.32
    # Monthly base TDS = 54,712.32 / 12 = 4,559.36
    tax_relief = compute_annual_tax(Decimal("1252608.00"))
    assert tax_relief == Decimal("54712.32")
    monthly_relief = compute_monthly_tds(
        monthly_fixed_gross=Decimal("110634"),
        variable_pay=Decimal("0"),
        overtime_pay=Decimal("0"),
        payable_days=Decimal("30"),
        calendar_days=Decimal("30"),
    )
    assert monthly_relief == Decimal("4559.36")

    # 3. High bracket with bonus: EMP-0002 (mfg 144,460, var 34,670.40)
    # Base annual tax with cess = 136,972.16 -> monthly 11,414.34666...
    # Tax on 34,670.40 bonus @ 20% + 4% cess = 7,211.4432
    # Total monthly TDS = 18,625.79
    monthly_bonus_tds = compute_monthly_tds(
        monthly_fixed_gross=Decimal("144460"),
        variable_pay=Decimal("34670.40"),
        overtime_pay=Decimal("0"),
        payable_days=Decimal("30"),
        calendar_days=Decimal("30"),
    )
    assert monthly_bonus_tds == Decimal("18625.79")


def test_days_employed_mid_month_joiners_and_leavers():
    """Verify days employed calculation for joiners, leavers, and full-month staff."""
    # Full month April 2025 (30 days)
    assert calculate_days_employed("2025-04-01", "2025-04-30", "2020-01-01", None) == 30

    # Mid-month joiner: hired April 11, 2025 -> 20 days
    assert calculate_days_employed("2025-04-01", "2025-04-30", "2025-04-11", None) == 20

    # Mid-month leaver: exited April 7, 2025 -> 7 days
    assert calculate_days_employed("2025-04-01", "2025-04-30", "2022-07-01", "2025-04-07") == 7

    # Both mid-month join and exit: joined April 5, exited April 25 -> 21 days
    assert calculate_days_employed("2025-04-01", "2025-04-30", "2025-04-05", "2025-04-25") == 21


def test_hand_checked_rows_match_official_data():
    """Verify 6 ground-truth hand-checked rows from payroll_items.csv in PR-2025-04."""
    # 1. EMP-0002: Executive leadership, bonus, high bracket TDS
    c_0002 = {
        "BASIC": Decimal("57784"),
        "HRA": Decimal("28892"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("54934"),
    }
    r_0002 = calculate_employee_month(
        monthly_components=c_0002,
        calendar_days=30,
        days_employed=30,
        lop_days=0.0,
        monthly_fixed_gross=144460,
        variable_pay=Decimal("34670.40"),
        variable_pay_type="Performance Bonus",
        pf_applicable="Y",
        employment_type="Permanent",
    )
    assert r_0002["gross_pay"] == 179130.40
    assert r_0002["pf_employee"] == 1800.00
    assert r_0002["professional_tax"] == 200.00
    assert r_0002["tds"] == 18625.79
    assert r_0002["total_deductions"] == 20625.79
    assert r_0002["net_pay"] == 158504.61
    assert r_0002["employer_cost"] == 180930.40

    # 2. EMP-0011: LOP 0.5 days, Overtime 1.5h, PF basic < 15k, no TDS
    c_0011 = {
        "BASIC": Decimal("9616"),
        "HRA": Decimal("4808"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("6767"),
    }
    r_0011 = calculate_employee_month(
        monthly_components=c_0011,
        calendar_days=30,
        days_employed=30,
        lop_days=0.5,
        monthly_fixed_gross=24041,
        overtime_hours=1.5,
        overtime_eligible="Y",
        variable_pay=Decimal("12982.14"),
        pf_applicable="Y",
        employment_type="Permanent",
    )
    assert r_0011["payable_days"] == 29.5
    assert r_0011["earned_fixed_pay"] == 23640.32
    assert r_0011["overtime_pay"] == 346.75
    assert r_0011["gross_pay"] == 36969.21
    assert r_0011["pf_employee"] == 1134.69
    assert r_0011["esi_employee"] == 0.00
    assert r_0011["professional_tax"] == 200.00
    assert r_0011["tds"] == 0.00
    assert r_0011["total_deductions"] == 1334.69
    assert r_0011["net_pay"] == 35634.52
    assert r_0011["employer_cost"] == 38103.90

    # 3. EMP-0029: LOP 1.0 day, bonus, PF capped at 1800, no TDS
    c_0029 = {
        "BASIC": Decimal("26966"),
        "HRA": Decimal("13483"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("24115"),
    }
    r_0029 = calculate_employee_month(
        monthly_components=c_0029,
        calendar_days=30,
        days_employed=30,
        lop_days=1.0,
        monthly_fixed_gross=67414,
        variable_pay=Decimal("52582.92"),
        pf_applicable="Y",
        employment_type="Permanent",
    )
    assert r_0029["payable_days"] == 29.0
    assert r_0029["earned_fixed_pay"] == 65166.87
    assert r_0029["gross_pay"] == 117749.79
    assert r_0029["pf_employee"] == 1800.00
    assert r_0029["professional_tax"] == 200.00
    assert r_0029["tds"] == 0.00
    assert r_0029["total_deductions"] == 2000.00
    assert r_0029["net_pay"] == 115749.79
    assert r_0029["employer_cost"] == 119549.79

    # 4. EMP-0049: LOP 1.0 day, large bonus, 30% slab TDS with LOP pro-ration
    c_0049 = {
        "BASIC": Decimal("186150"),
        "HRA": Decimal("93075"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("183300"),
    }
    r_0049 = calculate_employee_month(
        monthly_components=c_0049,
        calendar_days=30,
        days_employed=30,
        lop_days=1.0,
        monthly_fixed_gross=465375,
        variable_pay=Decimal("362992.50"),
        pf_applicable="Y",
        employment_type="Permanent",
    )
    assert r_0049["payable_days"] == 29.0
    assert r_0049["earned_fixed_pay"] == 449862.50
    assert r_0049["gross_pay"] == 812855.00
    assert r_0049["tds"] == 216539.09
    assert r_0049["total_deductions"] == 218539.09
    assert r_0049["net_pay"] == 594315.91
    assert r_0049["employer_cost"] == 814655.00

    # 5. EMP-0131: ESI applicable (monthly fixed gross 19,383 <= 21,000)
    c_0131 = {
        "BASIC": Decimal("7753"),
        "HRA": Decimal("3876"),
        "CONV": Decimal("800"),
        "MED": Decimal("0"),
        "SPECIAL": Decimal("6954"),
    }
    r_0131 = calculate_employee_month(
        monthly_components=c_0131,
        calendar_days=30,
        days_employed=30,
        lop_days=0.0,
        monthly_fixed_gross=19383,
        overtime_hours=9.0,
        overtime_eligible="Y",
        variable_pay=Decimal("10466.82"),
        pf_applicable="Y",
        employment_type="Permanent",
    )
    assert r_0131["gross_pay"] == 31527.20
    assert r_0131["pf_employee"] == 930.36
    assert r_0131["esi_employee"] == 236.45
    assert r_0131["professional_tax"] == 200.00
    assert r_0131["tds"] == 0.00
    assert r_0131["total_deductions"] == 1366.81
    assert r_0131["net_pay"] == 30160.39
    assert r_0131["esi_employer"] == 1024.63
    assert r_0131["employer_cost"] == 33482.19

    # 6. EMP-0303: Staff loan recovery (other_deductions = 3000)
    c_0303 = {
        "BASIC": Decimal("96422"),
        "HRA": Decimal("48211"),
        "CONV": Decimal("1600"),
        "MED": Decimal("1250"),
        "SPECIAL": Decimal("93571"),
    }
    r_0303 = calculate_employee_month(
        monthly_components=c_0303,
        calendar_days=30,
        days_employed=30,
        lop_days=0.0,
        monthly_fixed_gross=241054,
        variable_pay=Decimal("57852.96"),
        pf_applicable="Y",
        other_deductions=Decimal("3000"),
        employment_type="Permanent",
    )
    assert r_0303["gross_pay"] == 298906.96
    assert r_0303["other_deductions"] == 3000.00
    assert r_0303["tds"] == 54908.97
    assert r_0303["total_deductions"] == 59908.97
    assert r_0303["net_pay"] == 238997.99
