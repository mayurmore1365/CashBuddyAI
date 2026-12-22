"""Comprehensive automated test suite for CashBuddy AI backend."""

from datetime import date, timedelta
import io
import os
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
os.environ["DATABASE_URL"] = "sqlite:///./test_cashbuddy.db"
os.environ["ENVIRONMENT"] = "development"
os.environ["ALLOW_DEV_RESET_PREVIEW"] = "true"
os.environ["EMAIL_PROVIDER"] = "console"
os.environ["AI_PROVIDER"] = "disabled"
os.environ["SECRET_KEY"] = "test-only-super-secret-key-at-least-32-chars"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import Base, SessionLocal, engine
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models.user import User


@pytest.fixture(scope="module")
def client():
    db_file = Path("./test_cashbuddy.db")
    if db_file.exists():
        db_file.unlink()
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if db_file.exists():
        try:
            db_file.unlink()
        except OSError:
            pass


def _register_and_login(client: TestClient, email: str, password: str = "StrongPass1!", name: str = "Test User"):
    rate_limiter.reset()
    reg = client.post("/api/auth/register", json={
        "full_name": name,
        "email": email,
        "password": password,
        "confirm_password": password,
    })
    assert reg.status_code == 201, reg.text
    tokens = reg.json()
    assert "access_token" in tokens and "refresh_token" in tokens
    assert "dev_otp_preview" not in tokens
    assert "otp_expires_in_minutes" not in tokens
    assert tokens["user"]["is_email_verified"] is True
    assert tokens["user"]["onboarding_completed"] is False

    # Immediate login with newly registered account works
    immediate_login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert immediate_login.status_code == 200, immediate_login.text
    return tokens


def test_otp_removed_and_legacy_accounts_supported(client):
    rate_limiter.reset()
    # Removed OTP endpoints return 404
    assert client.post("/api/auth/verify-otp", json={"email": "x@example.com", "otp": "123456"}).status_code == 404
    assert client.post("/api/auth/resend-otp", json={"email": "x@example.com"}).status_code == 404

    # Seed legacy unverified, verified, and inactive accounts in isolated test DB
    db = SessionLocal()
    try:
        db.add_all([
            User(
                full_name="Legacy Unverified",
                email="legacy.unverified@example.com",
                password_hash=hash_password("LegacyPass1!"),
                is_email_verified=False,
                is_active=True,
            ),
            User(
                full_name="Legacy Verified",
                email="legacy.verified@example.com",
                password_hash=hash_password("LegacyPass1!"),
                is_email_verified=True,
                is_active=True,
            ),
            User(
                full_name="Inactive User",
                email="inactive@example.com",
                password_hash=hash_password("LegacyPass1!"),
                is_email_verified=False,
                is_active=False,
            ),
        ])
        db.commit()
    finally:
        db.close()

    # Existing unverified account can log in with valid password (DB flag remains False)
    u_ok = client.post("/api/auth/login", json={"email": "legacy.unverified@example.com", "password": "LegacyPass1!"})
    assert u_ok.status_code == 200, u_ok.text
    assert u_ok.json()["user"]["is_email_verified"] is False

    # Wrong password rejected
    assert client.post("/api/auth/login", json={"email": "legacy.unverified@example.com", "password": "WrongPassword!"}).status_code == 401

    # Duplicate registration against existing unverified account returns 409
    assert client.post("/api/auth/register", json={
        "full_name": "Attacker",
        "email": "legacy.unverified@example.com",
        "password": "AttackerPass1!",
        "confirm_password": "AttackerPass1!",
    }).status_code == 409

    # Existing verified account still logs in and rejects wrong password
    assert client.post("/api/auth/login", json={"email": "legacy.verified@example.com", "password": "LegacyPass1!"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "legacy.verified@example.com", "password": "WrongPassword!"}).status_code == 401

    # Duplicate registration against existing verified account returns 409
    assert client.post("/api/auth/register", json={
        "full_name": "Duplicate",
        "email": "legacy.verified@example.com",
        "password": "AnotherPass1!",
        "confirm_password": "AnotherPass1!",
    }).status_code == 409

    # Inactive account is still rejected
    assert client.post("/api/auth/login", json={"email": "inactive@example.com", "password": "LegacyPass1!"}).status_code == 403


def _auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_health_check(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["database_connected"] is True


def test_full_auth_onboarding_and_password_reset(client):
    tokens = _register_and_login(client, "alice@example.com", name="Alice Verma")
    hdr = _auth_header(tokens["access_token"])

    # Onboarding
    ob = client.post("/api/users/onboarding", headers=hdr, json={
        "current_balance": "50000.00",
        "monthly_income": "60000.00",
        "income_source": "Salary",
        "income_frequency": "monthly",
        "expected_income_day": 1,
        "monthly_savings_target": "15000.00",
        "emergency_fund_target": "120000.00",
        "commitments": {"rent": "15000", "internet": "999"},
    })
    assert ob.status_code == 200, ob.text
    assert ob.json()["onboarding_completed"] is True

    # Refresh token rotation
    ref = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    new_refresh = ref.json()["refresh_token"]
    assert new_refresh != tokens["refresh_token"]

    # Reusing old refresh token must fail
    reused = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401

    # Forgot + reset password
    fp = client.post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    assert fp.status_code == 200
    reset_tok = fp.json()["dev_reset_token_preview"]

    rp = client.post("/api/auth/reset-password", json={
        "token": reset_tok,
        "new_password": "NewStrongPassword2!",
        "confirm_password": "NewStrongPassword2!",
    })
    assert rp.status_code == 200

    # Old password fails, new password works
    assert client.post("/api/auth/login", json={"email": "alice@example.com", "password": "StrongPass1!"}).status_code == 401
    login_new = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword2!"})
    assert login_new.status_code == 200


def test_transactions_categorization_and_user_isolation(client):
    alice_login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword2!"})
    alice_hdr = _auth_header(alice_login.json()["access_token"])

    bob_tokens = _register_and_login(client, "bob@example.com", name="Bob Patel")
    bob_hdr = _auth_header(bob_tokens["access_token"])

    today = date.today().isoformat()
    # Auto-categorization: Swiggy -> Food
    tx1 = client.post("/api/transactions", headers=alice_hdr, json={
        "title": "Swiggy Dinner",
        "amount": "650.00",
        "transaction_type": "expense",
        "transaction_date": today,
        "merchant": "Swiggy",
        "description": "UPI/123/Swiggy/pay",
    })
    assert tx1.status_code == 201, tx1.text
    assert tx1.json()["category"]["name"] == "Food"
    tx1_id = tx1.json()["id"]

    # Add salary income
    inc = client.post("/api/transactions", headers=alice_hdr, json={
        "title": "Salary Credit",
        "amount": "60000.00",
        "transaction_type": "income",
        "transaction_date": today,
        "merchant": "ACME Corp",
    })
    assert inc.status_code == 201

    # Bob CANNOT read, update, or delete Alice's transaction
    assert client.get(f"/api/transactions/{tx1_id}", headers=bob_hdr).status_code == 404
    assert client.put(f"/api/transactions/{tx1_id}", headers=bob_hdr, json={"title": "Hacked"}).status_code == 404
    assert client.delete(f"/api/transactions/{tx1_id}", headers=bob_hdr).status_code == 404

    # Alice updates transaction and creates rule
    cats = client.get("/api/categories?type=expense", headers=alice_hdr).json()
    groceries_id = next(c["id"] for c in cats if c["name"] == "Groceries")
    upd = client.put(f"/api/transactions/{tx1_id}", headers=alice_hdr, json={
        "category_id": groceries_id,
        "create_rule_from_override": True,
    })
    assert upd.status_code == 200
    assert upd.json()["category"]["name"] == "Groceries"

    # Verify user rule takes precedence over default keyword
    tx2 = client.post("/api/transactions", headers=alice_hdr, json={
        "title": "Swiggy Instamart",
        "amount": "450.00",
        "transaction_type": "expense",
        "transaction_date": today,
        "merchant": "Swiggy",
    })
    assert tx2.status_code == 201
    assert tx2.json()["category"]["name"] == "Groceries"
    assert tx2.json()["categorization_source"] == "rule"

    # Delete tx2 cleanly
    assert client.delete(f"/api/transactions/{tx2.json()['id']}", headers=alice_hdr).status_code == 204


def test_csv_and_xlsx_statement_import_and_dedup(client):
    alice_login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword2!"})
    hdr = _auth_header(alice_login.json()["access_token"])

    csv_content = (
        "Date,Description,Debit,Credit\n"
        f"{date.today().strftime('%d-%m-%Y')},Zomato Order #991,499.00,\n"
        f"{date.today().strftime('%d-%m-%Y')},Uber Trip Airport,820.00,\n"
        f"{date.today().strftime('%d-%m-%Y')},Freelance Client Payout,,12000.00\n"
    ).encode("utf-8")

    up = client.post("/api/imports/upload", headers=hdr, files={"file": ("hdfc_test.csv", csv_content, "text/csv")})
    assert up.status_code == 201, up.text
    preview = up.json()
    assert preview["summary"]["valid_rows"] == 3

    # Confirm import
    rows_to_import = [
        {
            "transaction_date": r["transaction_date"],
            "title": r["title"],
            "amount": r["amount"],
            "transaction_type": r["transaction_type"],
            "category_id": r["suggested_category_id"],
            "merchant": r["merchant"],
            "description": r["description"],
        }
        for r in preview["rows"]
    ]
    conf = client.post("/api/imports/confirm", headers=hdr, json={
        "statement_id": preview["statement_id"],
        "rows": rows_to_import,
    })
    assert conf.status_code == 200
    assert conf.json()["imported_count"] == 3

    # Re-uploading same CSV detects all 3 as duplicates!
    up2 = client.post("/api/imports/upload", headers=hdr, files={"file": ("hdfc_test.csv", csv_content, "text/csv")})
    assert up2.status_code == 201
    assert up2.json()["summary"]["duplicate_rows"] == 3

    # XLSX import test
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Transaction Date", "Narration", "Amount", "Type"])
    ws.append([date.today().isoformat(), "Netflix Monthly Plan", "649.00", "DR"])
    xbuf = io.BytesIO()
    wb.save(xbuf)
    up_xlsx = client.post(
        "/api/imports/upload",
        headers=hdr,
        files={"file": ("statement.xlsx", xbuf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_xlsx.status_code == 201, up_xlsx.text
    assert up_xlsx.json()["rows"][0]["suggested_category_name"] == "Subscriptions"


def test_budgets_goals_subscriptions_intelligence_ai_and_reports(client):
    alice_login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword2!"})
    hdr = _auth_header(alice_login.json()["access_token"])

    # Budget
    cats = client.get("/api/categories?type=expense", headers=hdr).json()
    food_id = next(c["id"] for c in cats if c["name"] == "Food")
    b = client.post("/api/budgets", headers=hdr, json={
        "category_id": food_id,
        "month": date.today().month,
        "year": date.today().year,
        "amount": "500.00",
    })
    assert b.status_code == 201, b.text
    assert b.json()["spent"] is not None

    # Savings Goal
    g = client.post("/api/goals", headers=hdr, json={
        "name": "Laptop Fund",
        "target_amount": "60000.00",
        "current_amount": "15000.00",
        "target_date": (date.today() + timedelta(days=180)).isoformat(),
        "priority": "high",
    })
    assert g.status_code == 201
    assert float(g.json()["completion_pct"]) == 25.0

    # Subscription + scheduled payment
    sub = client.post("/api/subscriptions", headers=hdr, json={
        "name": "Spotify Duo",
        "amount": "149.00",
        "frequency": "monthly",
        "next_due_date": (date.today() + timedelta(days=2)).isoformat(),
    })
    assert sub.status_code == 201
    sp_list = client.get("/api/scheduled-payments", headers=hdr).json()
    assert len(sp_list) >= 1

    # Dashboard, Forecast, Safe-to-Spend, Financial Health, Simulation
    assert client.get("/api/dashboard/summary", headers=hdr).status_code == 200
    assert client.get("/api/dashboard/charts", headers=hdr).status_code == 200
    assert client.get("/api/dashboard/insights", headers=hdr).status_code == 200
    fc = client.get("/api/forecast?horizon_days=30", headers=hdr)
    assert fc.status_code == 200 and len(fc.json()["series"]) == 30
    sts = client.get("/api/safe-to-spend", headers=hdr)
    assert sts.status_code == 200 and "safe_to_spend" in sts.json()
    fh = client.get("/api/financial-health", headers=hdr)
    assert fh.status_code == 200 and 0 <= fh.json()["overall_score"] <= 100

    sim = client.post("/api/simulation", headers=hdr, json={
        "scenario_type": "one_time_purchase",
        "label": "Buy Laptop",
        "one_time_expense": "60000.00",
        "horizon_months": 6,
    })
    assert sim.status_code == 200 and sim.json()["is_hypothetical"] is True

    # AI Assistant grounded reply + user isolation
    chat = client.post("/api/ai/chat", headers=hdr, json={"message": "Can I afford a ₹20,000 purchase?"})
    assert chat.status_code == 200
    assert chat.json()["message"]["role"] == "assistant"
    session_id = chat.json()["session_id"]

    bob_login = client.post("/api/auth/login", json={"email": "bob@example.com", "password": "StrongPass1!"})
    bob_hdr = _auth_header(bob_login.json()["access_token"])
    assert client.get(f"/api/ai/history?session_id={session_id}", headers=bob_hdr).status_code == 404

    # Reports CSV + PDF
    assert client.get("/api/reports/monthly", headers=hdr).status_code == 200
    csv_r = client.get("/api/reports/export/csv?period=monthly", headers=hdr)
    assert csv_r.status_code == 200 and "text/csv" in csv_r.headers["content-type"]
    pdf_r = client.get("/api/reports/export/pdf?period=monthly", headers=hdr)
    assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF")

    # Notifications + Privacy export
    notifs = client.get("/api/notifications", headers=hdr)
    assert notifs.status_code == 200
    exp = client.get("/api/users/privacy/export", headers=hdr)
    assert exp.status_code == 200 and "transactions" in exp.json()


def test_dashboard_month_selector(client):
    alice_login = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword2!"})
    hdr = _auth_header(alice_login.json()["access_token"])

    # Add known November 2026 income/expense and budget (isolated test DB)
    cats = client.get("/api/categories?type=expense", headers=hdr).json()
    food_id = next(c["id"] for c in cats if c["name"] == "Food")
    assert client.post("/api/transactions", headers=hdr, json={
        "title": "Nov Salary",
        "amount": "50000.00",
        "transaction_type": "income",
        "transaction_date": "2026-11-05",
    }).status_code == 201
    assert client.post("/api/transactions", headers=hdr, json={
        "title": "Nov Swiggy",
        "amount": "1200.00",
        "transaction_type": "expense",
        "category_id": food_id,
        "transaction_date": "2026-11-12",
    }).status_code == 201
    assert client.post("/api/budgets", headers=hdr, json={
        "category_id": food_id,
        "month": 11,
        "year": 2026,
        "amount": "3000.00",
    }).status_code == 201

    # Default (current month = December 2026) keeps working identically
    default_sum = client.get("/api/dashboard/summary", headers=hdr).json()
    assert default_sum["period_label"] == date.today().strftime("%B %Y")
    latest_balance = default_sum["current_balance"]

    # November 2026 returns exact November metrics while keeping latest current_balance
    nov_sum = client.get("/api/dashboard/summary?year=2026&month=11", headers=hdr).json()
    assert nov_sum["period_label"] == "November 2026"
    assert nov_sum["monthly_income"] == 50000.0
    assert nov_sum["monthly_expenses"] == 1200.0
    assert nov_sum["monthly_savings"] == 48800.0
    assert nov_sum["savings_rate"] == 97.6
    assert nov_sum["total_budget"] == 3000.0
    assert nov_sum["remaining_budget"] == 1800.0
    assert nov_sum["current_balance"] == latest_balance

    # Charts & insights update for November 2026
    nov_charts = client.get("/api/dashboard/charts?months=6&year=2026&month=11", headers=hdr).json()
    assert nov_charts["income_vs_expenses"][-1]["month"] == "Nov 26"
    assert any(item["name"] == "Food" and item["value"] == 1200.0 for item in nov_charts["spending_breakdown"])
    assert len(nov_charts["cash_flow_trend"]) == 30

    nov_insights = client.get("/api/dashboard/insights?year=2026&month=11", headers=hdr)
    assert nov_insights.status_code == 200
    assert "insights" in nov_insights.json()

    # Invalid month rejected
    assert client.get("/api/dashboard/summary?year=2026&month=13", headers=hdr).status_code == 422
