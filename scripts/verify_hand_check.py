import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import pandas as pd
from app.database import SessionLocal
from app.services.attendance_service import monthly_summary


def run_hand_check():
    db = SessionLocal()
    candidates = [
        BASE_DIR / "data" / "csv" / "attendance.csv",
        BASE_DIR / "03_Data" / "csv" / "attendance.csv",
        BASE_DIR.parent / "03_Data" / "csv" / "attendance.csv",
    ]
    csv_file = next((p for p in candidates if p.exists()), None)
    att_df = pd.read_csv(csv_file)
    att_apr = att_df[att_df["attendance_date"].str.startswith("2025-04")]

    test_emps = ["EMP-0002", "EMP-0011", "EMP-0029", "EMP-0098"]

    print("=" * 82)
    print(f"| {'Metric':<24} | {'Employee':<10} | {'Hand Count':>12} | {'Service Output':>14} | {'Status':<6} |")
    print("-" * 82)

    all_matched = True
    for emp in test_emps:
        sub = att_apr[att_apr["employee_id"] == emp]

        # Hand counts directly from filtered CSV rows
        h_present = int(((sub["status"] == "PRESENT") | (sub["status"] == "MISSING_CHECKOUT")).sum())
        h_wfh = int((sub["status"] == "WFH").sum())
        h_absent = int(((sub["status"] == "ABSENT") | (sub["status"] == "ABSENT_LOP")).sum())
        h_late = int(((sub["late_flag"] == "Y") | (sub["status"] == "LATE")).sum())
        h_mc = int(((sub["data_quality_flag"] == "MISSING_CHECKOUT") | (sub["status"] == "MISSING_CHECKOUT")).sum())
        h_paid_leave = float((sub["status"] == "PAID_LEAVE").sum())
        h_lop = float(((sub["status"] == "ABSENT_LOP") | (sub["status"] == "UNPAID_LEAVE")).sum() + 0.5 * (sub["status"] == "HALF_DAY_UNPAID").sum())
        h_ot = float(sub[sub["data_quality_flag"] != "MISSING_CHECKOUT"]["overtime_hours"].sum())

        hand_counts = {
            "days_present": h_present,
            "days_wfh": h_wfh,
            "days_absent": h_absent,
            "days_late": h_late,
            "missing_checkout_count": h_mc,
            "approved_paid_leave_days": h_paid_leave,
            "lop_days": h_lop,
            "overtime_hours": h_ot,
        }

        summary = monthly_summary(emp, "2025-04", db=db)

        prog_counts = {
            "days_present": summary["days_present"],
            "days_wfh": summary["days_wfh"],
            "days_absent": summary["days_absent"],
            "days_late": summary["days_late"],
            "missing_checkout_count": summary["missing_checkout_count"],
            "approved_paid_leave_days": summary["approved_paid_leave_days"],
            "lop_days": summary["lop_days"],
            "overtime_hours": summary["overtime_hours"],
        }

        for metric in hand_counts:
            h_val = hand_counts[metric]
            p_val = prog_counts[metric]
            match = "PASS" if h_val == p_val else "FAIL"
            if match != "PASS":
                all_matched = False
            print(f"| {metric:<24} | {emp:<10} | {h_val:>12} | {p_val:>14} | {match:<6} |")
        print("-" * 82)

    db.close()
    if all_matched:
        print("\nAll Hand-Checked Metrics EXACTLY MATCH Program Output! [SUCCESS]\n")
    else:
        print("\nSome metrics mismatched! [FAILURE]\n")


if __name__ == "__main__":
    run_hand_check()
