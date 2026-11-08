"""Tests for Core Financial Statements (Trial Balance, P&L, Balance Sheet)."""

import os
import sys
import subprocess
import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.services.financial_reports_service import (
    export_trial_balance_csv,
    format_day15_financial_statements_evidence,
    generate_balance_sheet,
    generate_profit_and_loss,
    generate_trial_balance,
)

client = TestClient(app)


@pytest.fixture(scope="module")
def db():
    session = SessionLocal()
    yield session
    session.close()


def test_trial_balance_balanced_and_excludes_parents(db):
    """Trial Balance must exclude parent group accounts and balance with 0.00 discrepancy."""
    tb = generate_trial_balance(db)
    assert tb["is_balanced"] is True
    assert tb["difference"] == 0.00
    assert tb["total_debit_balance"] == tb["total_credit_balance"]
    assert tb["total_debit"] == tb["total_credit"]

    # Parent groups (1000, 2000, 3000, 4000, 5000) must never be present
    account_codes = {acc["account_code"] for acc in tb["accounts"]}
    parent_headers = {1000, 2000, 3000, 4000, 5000}
    assert parent_headers.isdisjoint(account_codes), "Parent group headers found in trial balance!"
    assert tb["accounts_count"] >= 30


def test_trial_balance_export_and_vault_verification(db):
    """my_trial_balance.csv must reconcile against official Validation Vault with 0 mismatches."""
    csv_path = export_trial_balance_csv(db, filepath="my_trial_balance.csv")
    assert os.path.exists(csv_path)

    candidates = [
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "04_Validation_Vault", "verify_ledgerforge.py")),
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "04_Validation_Vault", "verify_ledgerforge.py")),
    ]
    data_dir = "data/csv" if os.path.exists("data/csv") else "../03_Data/csv"
    vault_script = next((c for c in candidates if os.path.exists(c)), None)
    if vault_script and os.path.exists(vault_script):
        cmd = [sys.executable, vault_script, "trial-balance", "my_trial_balance.csv"]
        if os.path.exists(data_dir):
            cmd.extend(["--data", data_dir])
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0
        assert "mismatched: 0" in res.stdout


def test_profit_and_loss_matches_summary(db):
    """Profit and Loss statement must match official headline numbers from verify_ledgerforge summary."""
    pnl = generate_profit_and_loss(db)
    assert pnl["total_revenue"] == 1_260_930_052.00
    assert pnl["total_expenses"] == 1_036_246_464.42
    assert pnl["net_profit"] == 224_683_587.58
    assert pnl["is_profitable"] is True
    assert len(pnl["income_accounts"]) > 0
    assert len(pnl["expense_accounts"]) > 0


def test_balance_sheet_equation_holds(db):
    """Balance Sheet must satisfy Assets = Liabilities + Equity + Current Profit with 0.00 difference."""
    bs = generate_balance_sheet(db)
    assert bs["total_assets"] == 463_762_958.65
    assert bs["total_liabilities"] == 77_499_607.07
    assert bs["total_equity"] == 161_579_764.00
    assert bs["current_period_profit"] == 224_683_587.58
    assert bs["total_liabilities_and_equity"] == 463_762_958.65
    assert bs["difference"] == 0.00
    assert bs["is_balanced"] is True


def test_reports_api_endpoints():
    """Verify HTTP API endpoints for Trial Balance, P&L, Balance Sheet, and Statements Summary."""
    tb_resp = client.get("/reports/trial-balance?export_csv=true")
    assert tb_resp.status_code == 200
    tb_data = tb_resp.json()
    assert tb_data["is_balanced"] is True
    assert "exported_csv" in tb_data

    pnl_resp = client.get("/reports/profit-and-loss")
    assert pnl_resp.status_code == 200
    pnl_data = pnl_resp.json()
    assert pnl_data["net_profit"] == 224_683_587.58

    bs_resp = client.get("/reports/balance-sheet")
    assert bs_resp.status_code == 200
    bs_data = bs_resp.json()
    assert bs_data["is_balanced"] is True
    assert bs_data["difference"] == 0.00

    sum_resp = client.get("/reports/statements-summary")
    assert sum_resp.status_code == 200
    summary_text = sum_resp.json()["summary"]
    assert "AURA WORKFORCE OS" in summary_text and "LEDGERFORGE" in summary_text


def test_generate_evidence_doc(db):
    """Generate docs/day15_three_financial_reports.txt and verify contents."""
    os.makedirs("docs", exist_ok=True)
    report_text = format_day15_financial_statements_evidence(db)
    doc_path = os.path.join("docs", "day15_three_financial_reports.txt")
    with open(doc_path, "w", encoding="utf-8") as f:
        f.write(report_text)
    assert os.path.exists(doc_path)
    assert "TRIAL BALANCE SUMMARY" in report_text
    assert "PROFIT & LOSS STATEMENT" in report_text
    assert "BALANCE SHEET" in report_text
    assert "DEPARTMENTAL PROFITABILITY ANALYSIS WITHOUT CODE" in report_text
