"""Comprehensive automated tests for upgraded bank & Google Pay statement importer.

Uses strictly synthetic / anonymized fixtures and an isolated temporary SQLite database.
Never touches cashbuddy_dev.db or Neon production.
"""

from datetime import date
import io
import os
from pathlib import Path
import sys

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

# Configure isolated test environment BEFORE importing app modules
os.environ["DATABASE_URL"] = "sqlite:///./test_statement_imports.db"
os.environ["ENVIRONMENT"] = "development"
os.environ["EMAIL_PROVIDER"] = "console"
os.environ["AI_PROVIDER"] = "disabled"
os.environ["SECRET_KEY"] = "test-only-import-suite-secret-key-min-32-chars"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import Base, engine
from app.core.rate_limit import rate_limiter
from app.main import app


# ---------------------------------------------------------------------------
# Synthetic PDF Generators (100% anonymized)
# ---------------------------------------------------------------------------

def _make_pdf(pages_draw_fn) -> bytes:
    """Create a multi-page synthetic PDF using reportlab."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for fn in pages_draw_fn:
        fn(c)
        c.showPage()
    c.save()
    return buf.getvalue()


def _make_gpay_multipage_pdf() -> bytes:
    """Synthetic 2-page Google Pay statement with Paid to, Received from, decimals,
    whole numbers, Indian commas, missing optional fields, summary totals, and a
    transaction split across the page boundary."""

    def page1(c: canvas.Canvas):
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, 800, "Google Pay Transaction Statement")
        c.setFont("Helvetica", 10)
        c.drawString(40, 780, "Transaction statement period")
        c.drawString(40, 765, "01 Oct, 2026 - 31 Oct, 2026")
        c.drawString(40, 745, "Total sent: Rs. 129,484.56")
        c.drawString(260, 745, "Total received: Rs. 15,000.00")
        c.drawString(40, 730, "Note: Self transfers are not included in the totals.")

        c.setFont("Helvetica-Bold", 9)
        c.drawString(40, 700, "Date & time")
        c.drawString(160, 700, "Transaction details")
        c.drawString(470, 700, "Amount")

        c.setFont("Helvetica", 9)
        # Tx 1: Paid to Swiggy (whole number, no comma)
        c.drawString(40, 670, "01 Oct, 2026")
        c.drawString(160, 670, "Paid to Swiggy")
        c.drawString(470, 670, "Rs. 450")
        c.drawString(40, 656, "08:15 PM")
        c.drawString(160, 656, "UPI Transaction ID: 601234567891")
        c.drawString(160, 642, "Paid by HDFC Bank XXXX1122")

        # Tx 2: Received from Rohan Verma (decimal)
        c.drawString(40, 610, "03 Oct, 2026")
        c.drawString(160, 610, "Received from Rohan Verma")
        c.drawString(470, 610, "Rs. 15,000.00")
        c.drawString(40, 596, "10:05 AM")
        c.drawString(160, 596, "UPI Transaction ID: 601234567892")
        c.drawString(160, 582, "Paid to HDFC Bank XXXX1122")

        # Tx 3: Paid to Amazon India (4-digit uncomma'd amount)
        c.drawString(40, 550, "05 Oct, 2026")
        c.drawString(160, 550, "Paid to Amazon India")
        c.drawString(470, 550, "Rs. 1250")
        c.drawString(40, 536, "04:20 PM")
        c.drawString(160, 536, "UPI Transaction ID: 601234567893")

        # Tx 4: Same date, same merchant & amount as Tx 1, distinct UPI ID
        c.drawString(40, 505, "01 Oct, 2026")
        c.drawString(160, 505, "Paid to Swiggy")
        c.drawString(470, 505, "Rs. 450")
        c.drawString(40, 491, "09:45 PM")
        c.drawString(160, 491, "UPI Transaction ID: 601234567894")

        # Tx 5: Missing optional fields (no time, no UPI ID, no account info)
        c.drawString(40, 460, "07 Oct, 2026")
        c.drawString(160, 460, "Paid to Uber India")
        c.drawString(470, 460, "Rs. 334.56")

        # Tx 6: STARTS on Page 1, finishes on Page 2 (cross-page boundary split!)
        c.drawString(40, 80, "12 Oct, 2026")
        c.drawString(160, 80, "Paid to Landlord Rentals")
        c.drawString(40, 66, "11:30 AM")

        c.drawString(260, 30, "Page 1 of 2")

    def page2(c: canvas.Canvas):
        c.setFont("Helvetica", 9)
        # Continuation of Tx 6 from Page 1
        c.drawString(160, 790, "UPI Transaction ID: 601234567896")
        c.drawString(160, 776, "Paid by SBI Bank XXXX9988")
        c.drawString(470, 776, "Rs. 1,25,000.00")

        # Tx 7: Paid to Blinkit (decimal)
        c.drawString(40, 730, "18 Oct, 2026")
        c.drawString(160, 730, "Paid to Blinkit")
        c.drawString(470, 730, "Rs. 2,000.00")
        c.drawString(40, 716, "06:10 PM")
        c.drawString(160, 716, "UPI Transaction ID: 601234567897")

        # Self transfer (should be flagged for review, NOT silently ignored)
        c.drawString(40, 670, "20 Oct, 2026")
        c.drawString(160, 670, "Self transfer to ICICI Savings")
        c.drawString(470, 670, "Rs. 5,000.00")
        c.drawString(40, 656, "02:00 PM")
        c.drawString(160, 656, "UPI Transaction ID: 601234567898")

        c.drawString(260, 30, "Page 2 of 2")

    return _make_pdf([page1, page2])


def _make_gpay_discrepancy_pdf() -> bytes:
    """Google Pay PDF whose reported summary total intentionally differs from extracted sum."""
    def page1(c: canvas.Canvas):
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, 800, "Google Pay Transaction Statement")
        c.setFont("Helvetica", 10)
        c.drawString(40, 775, "Total sent: Rs. 9,999.00")
        c.drawString(40, 760, "Total received: Rs. 500.00")
        c.setFont("Helvetica", 9)
        c.drawString(40, 710, "10 Nov, 2025")
        c.drawString(160, 710, "Paid to Zomato")
        c.drawString(470, 710, "Rs. 320.50")
        c.drawString(160, 695, "UPI Transaction ID: 709988776655")
    return _make_pdf([page1])


def _make_bank_debit_credit_pdf() -> bytes:
    """Multi-page Indian bank statement with separate Date, Narration, Debit, Credit, Balance columns."""
    def page1(c: canvas.Canvas):
        c.setFont("Courier-Bold", 11)
        c.drawString(30, 800, "SYNTHETIC NATIONAL BANK - ACCOUNT STATEMENT")
        c.setFont("Courier", 8.5)
        c.drawString(30, 760, "Date         Narration                         Debit         Credit       Balance")
        c.drawString(30, 742, "01/10/2026   SALARY CREDIT ACME CORP                        75,000.00   1,25,000.00")
        c.drawString(30, 724, "02/10/2026   UPI/4099112233/SWIGGY/ORDER         540.50                 1,24,459.50")
        c.drawString(30, 706, "             ONLINE FOOD DELIVERY")
        c.drawString(30, 688, "04-10-2026   NETFLIX SUBSCRIPTION                649.00                 1,23,810.50")
        c.drawString(30, 670, "05 Oct 2026  NEFT UTR9988776655 REFUND                       1,200.00   1,25,010.50")
        c.drawString(240, 30, "Page 1 of 2")

    def page2(c: canvas.Canvas):
        c.setFont("Courier", 8.5)
        c.drawString(30, 780, "Date         Narration                         Debit         Credit       Balance")
        c.drawString(30, 762, "2026-10-08   HPCL PETROL PUMP                  2,100.00                 1,22,910.50")
        c.drawString(30, 744, "10/10/2026   APOLLO PHARMACY                     380.25                 1,22,530.25")
        c.drawString(240, 30, "Page 2 of 2")

    return _make_pdf([page1, page2])


def _make_bank_amount_type_pdf() -> bytes:
    """Bank statement with combined Amount + Type column including an unsigned ambiguous row."""
    def page1(c: canvas.Canvas):
        c.setFont("Courier", 8.5)
        c.drawString(30, 780, "Date         Description                   Amount       Type     Balance")
        c.drawString(30, 760, "01/09/2026   BIGBASKET GROCERIES         1,450.00       DR      20,000.00")
        c.drawString(30, 742, "02/09/2026   FREELANCE INVOICE 42       25,000.00       CR      45,000.00")
        c.drawString(30, 724, "03/09/2026   TRANSFER FROM ABC             500.00               45,500.00")
    return _make_pdf([page1])


def _make_unrecognized_pdf() -> bytes:
    def page1(c: canvas.Canvas):
        c.setFont("Helvetica", 12)
        c.drawString(40, 760, "Quarterly Product Roadmap Document")
        c.drawString(40, 740, "This PDF contains plenty of readable text but no bank transactions or tables.")
        c.drawString(40, 720, "Milestone 1: Launch dashboard improvements across desktop and mobile devices.")
    return _make_pdf([page1])


def _make_empty_pdf() -> bytes:
    return _make_pdf([lambda _c: None])


def _make_scanned_image_pdf() -> bytes:
    img = Image.new("RGB", (400, 200), color="white")
    ibuf = io.BytesIO()
    img.save(ibuf, format="PNG")
    ibuf.seek(0)

    def page1(c: canvas.Canvas):
        c.drawImage(ImageReader(ibuf), 40, 500, width=300, height=150)
    return _make_pdf([page1])


def _make_mixed_pdf() -> bytes:
    img = Image.new("RGB", (300, 150), color="white")
    ibuf = io.BytesIO()
    img.save(ibuf, format="PNG")
    ibuf.seek(0)

    def page1(c: canvas.Canvas):
        c.setFont("Courier", 8.5)
        c.drawString(30, 780, "Date         Narration                     Debit     Credit     Balance")
        c.drawString(30, 760, "05/11/2026   ZOMATO ORDER                 399.00               10,000.00")

    def page2(c: canvas.Canvas):
        c.drawImage(ImageReader(ibuf), 40, 500, width=300, height=150)

    return _make_pdf([page1, page2])


def _make_password_protected_pdf() -> bytes:
    raw = _make_bank_debit_credit_pdf()
    reader = PdfReader(io.BytesIO(raw))
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)
    writer.encrypt("secret123")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ---------------------------------------------------------------------------
# Fixtures & Helpers
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client():
    db_file = Path("./test_statement_imports.db")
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


def _register_user(client: TestClient, email: str, name: str):
    rate_limiter.reset()
    r = client.post("/api/auth/register", json={
        "full_name": name,
        "email": email,
        "password": "StrongPassword1!",
        "confirm_password": "StrongPassword1!",
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _upload(client: TestClient, headers: dict, filename: str, content: bytes, mime: str):
    return client.post("/api/imports/upload", headers=headers, files={"file": (filename, content, mime)})


def _confirm_selected(client: TestClient, headers: dict, preview: dict):
    rows = [
        {
            "transaction_date": r["transaction_date"],
            "transaction_time": r.get("transaction_time"),
            "title": r["title"],
            "amount": r["amount"],
            "transaction_type": r["transaction_type"],
            "category_id": r["suggested_category_id"],
            "merchant": r.get("merchant"),
            "description": r["description"],
            "reference_id": r.get("reference_id"),
            "reference_type": r.get("reference_type"),
            "account_info": r.get("account_info"),
            "payment_method": r.get("payment_method", "UPI"),
            "needs_review": r["validation_status"] == "needs_review",
            "categorization_source": r.get("categorization_source"),
            "categorization_confidence": r.get("confidence"),
        }
        for r in preview["rows"]
        if r["is_valid"] and not r["is_duplicate"] and r["include"]
    ]
    return client.post("/api/imports/confirm", headers=headers, json={
        "statement_id": preview["statement_id"],
        "rows": rows,
    })


# ---------------------------------------------------------------------------
# A. Google Pay PDF Tests
# ---------------------------------------------------------------------------

def test_gpay_multipage_crosspage_reconciliation_and_dedup(client):
    hdr = _register_user(client, "gpay.user@example.com", "GPay Tester")
    pdf_bytes = _make_gpay_multipage_pdf()

    resp = _upload(client, hdr, "gpay_oct_2026.pdf", pdf_bytes, "application/pdf")
    assert resp.status_code == 201, resp.text
    preview = resp.json()

    assert preview["statement_format"] == "google_pay_pdf"
    assert preview["page_count"] == 2
    assert preview["extraction_status"] == "success"

    rows = preview["rows"]
    # Expected 8 blocks: Swiggy(450), Rohan(15000), Amazon(1250), Swiggy(450), Uber(334.56),
    # Landlord(125000 cross-page), Blinkit(2000), Self transfer(5000)
    assert len(rows) == 8, f"Got {len(rows)} rows: {[r['title'] for r in rows]}"

    # Check Swiggy x2 on same date NOT treated as duplicates (distinct UPI IDs)
    swiggy_rows = [r for r in rows if "swiggy" in r["title"].lower()]
    assert len(swiggy_rows) == 2
    assert all(not r["is_duplicate"] for r in swiggy_rows)
    assert {r["reference_id"] for r in swiggy_rows} == {"601234567891", "601234567894"}
    assert all(r["suggested_category_name"] == "Food" for r in swiggy_rows)

    # Check Received from Rohan -> income
    rohan = next(r for r in rows if "rohan" in r["title"].lower())
    assert rohan["transaction_type"] == "income"
    assert float(rohan["amount"]) == 15000.00
    assert rohan["transaction_time"] == "10:05 AM"
    assert rohan["reference_id"] == "601234567892"

    # Check 4-digit uncomma'd amount parsed COMPLETELY (1250, not 125!)
    amazon = next(r for r in rows if "amazon" in r["title"].lower())
    assert float(amazon["amount"]) == 1250.00
    assert amazon["suggested_category_name"] == "Shopping"

    # Check missing optional fields (Uber)
    uber = next(r for r in rows if "uber" in r["title"].lower())
    assert float(uber["amount"]) == 334.56
    assert uber["reference_id"] is None
    assert uber["transaction_time"] is None
    assert uber["suggested_category_name"] == "Transportation"

    # Check cross-page transaction stitched accurately (Landlord Rentals ₹1,25,000.00)
    landlord = next(r for r in rows if "landlord" in r["title"].lower())
    assert landlord["transaction_date"] == "2026-10-12"
    assert landlord["transaction_time"] == "11:30 AM"
    assert float(landlord["amount"]) == 125000.00
    assert landlord["reference_id"] == "601234567896"
    assert landlord["account_info"] and "SBI Bank" in landlord["account_info"]

    # Check self transfer flagged for review and NOT auto-included
    self_tx = next(r for r in rows if "self transfer" in r["description"].lower())
    assert self_tx["validation_status"] == "needs_review"
    assert self_tx["include"] is False
    assert self_tx["direction_ambiguous"] is True

    # Confirm reconciliation info present & notes self-transfer exclusion
    recon = preview["reconciliation"]
    assert recon is not None
    assert recon["has_self_transfer_exclusion"] is True
    assert recon["reported_total_debit"] == 129484.56
    assert recon["reported_total_credit"] == 15000.00

    # Confirm import of ready rows (Rohan Verma is peer income with no keyword, so safely held in needs_review)
    conf = _confirm_selected(client, hdr, preview)
    assert conf.status_code == 200, conf.text
    imported_ref_ids = {
        r["reference_id"] for r in preview["rows"]
        if r["is_valid"] and r["include"] and r.get("reference_id")
    }
    imported = conf.json()["imported_count"]
    assert imported >= 5

    # Re-upload SAME statement -> every previously imported row is flagged as duplicate!
    resp2 = _upload(client, hdr, "gpay_oct_2026.pdf", pdf_bytes, "application/pdf")
    assert resp2.status_code == 201
    p2 = resp2.json()
    assert p2["summary"]["duplicate_rows"] == imported
    assert all(r["is_duplicate"] for r in p2["rows"] if r["reference_id"] in imported_ref_ids)


def test_gpay_reconciliation_discrepancy_reported(client):
    hdr = _register_user(client, "gpay.disc@example.com", "Disc Tester")
    resp = _upload(client, hdr, "gpay_disc.pdf", _make_gpay_discrepancy_pdf(), "application/pdf")
    assert resp.status_code == 201
    preview = resp.json()
    assert preview["reconciliation"]["status"] == "discrepancy"
    assert preview["reconciliation"]["extracted_total_debit"] == 320.50
    assert preview["reconciliation"]["reported_total_debit"] == 9999.00


# ---------------------------------------------------------------------------
# B. General Bank Statement PDF Tests
# ---------------------------------------------------------------------------

def test_bank_pdf_debit_credit_running_balance_ignored(client):
    hdr = _register_user(client, "bank.dc@example.com", "Bank Tester")
    resp = _upload(client, hdr, "bank_stmt.pdf", _make_bank_debit_credit_pdf(), "application/pdf")
    assert resp.status_code == 201, resp.text
    preview = resp.json()

    assert preview["statement_format"] == "bank_statement_pdf"
    assert preview["page_count"] == 2
    rows = preview["rows"]
    assert len(rows) == 6, f"Got {len(rows)}: {[(r['transaction_date'], r['title'], r['amount']) for r in rows]}"

    # Salary credit (NOT balance 1,25,000.00!)
    sal = next(r for r in rows if "salary" in r["description"].lower())
    assert sal["transaction_type"] == "income"
    assert float(sal["amount"]) == 75000.00
    assert sal["suggested_category_name"] == "Salary"

    # Wrapped narration Swiggy
    swiggy = next(r for r in rows if "swiggy" in r["description"].lower())
    assert swiggy["transaction_type"] == "expense"
    assert float(swiggy["amount"]) == 540.50
    assert "ONLINE FOOD DELIVERY" in swiggy["description"]
    assert swiggy["suggested_category_name"] == "Food"

    # DD-MM-YYYY Netflix
    nf = next(r for r in rows if "netflix" in r["description"].lower())
    assert nf["transaction_date"] == "2026-10-04"
    assert float(nf["amount"]) == 649.00
    assert nf["suggested_category_name"] == "Subscriptions"

    # DD MMM YYYY NEFT refund
    ref = next(r for r in rows if "refund" in r["description"].lower())
    assert ref["transaction_date"] == "2026-10-05"
    assert ref["transaction_type"] == "income"
    assert float(ref["amount"]) == 1200.00
    assert ref["reference_id"] is not None

    # YYYY-MM-DD HPCL Petrol Pump
    fuel = next(r for r in rows if "hpcl" in r["description"].lower())
    assert fuel["transaction_date"] == "2026-10-08"
    assert float(fuel["amount"]) == 2100.00
    assert fuel["suggested_category_name"] == "Transportation"

    # Apollo Pharmacy
    med = next(r for r in rows if "apollo" in r["description"].lower())
    assert float(med["amount"]) == 380.25
    assert med["suggested_category_name"] == "Healthcare"


def test_bank_pdf_combined_amount_and_ambiguous_direction(client):
    hdr = _register_user(client, "bank.amt@example.com", "Amt Tester")
    resp = _upload(client, hdr, "bank_amt_type.pdf", _make_bank_amount_type_pdf(), "application/pdf")
    assert resp.status_code == 201
    rows = resp.json()["rows"]
    assert len(rows) == 3

    bb = next(r for r in rows if "bigbasket" in r["description"].lower())
    assert bb["transaction_type"] == "expense" and float(bb["amount"]) == 1450.00

    fl = next(r for r in rows if "freelance" in r["description"].lower())
    assert fl["transaction_type"] == "income" and float(fl["amount"]) == 25000.00

    # Unsigned amount without Cr/Dr MUST be flagged needs_review and unchecked
    amb = next(r for r in rows if "transfer from abc" in r["description"].lower())
    assert amb["direction_ambiguous"] is True
    assert amb["validation_status"] == "needs_review"
    assert amb["include"] is False
    assert len(amb["review_reasons"]) >= 1


# ---------------------------------------------------------------------------
# C. Failure Scenarios
# ---------------------------------------------------------------------------

def test_pdf_failure_scenarios(client):
    hdr = _register_user(client, "pdf.fail@example.com", "Fail Tester")

    # 1. Spoofed PDF extension
    r_spoof = _upload(client, hdr, "fake.pdf", b"not a pdf file at all", "application/pdf")
    assert r_spoof.status_code == 400

    # 2. Corrupt PDF
    r_corrupt = _upload(client, hdr, "corrupt.pdf", b"%PDF-1.4\n<<<garbage>>>", "application/pdf")
    assert r_corrupt.status_code == 201
    assert r_corrupt.json()["extraction_status"] == "corrupt_pdf"
    assert r_corrupt.json()["summary"]["valid_rows"] == 0
    assert "corrupted" in r_corrupt.json()["warning"].lower()

    # 3. Empty PDF
    r_empty = _upload(client, hdr, "empty.pdf", _make_empty_pdf(), "application/pdf")
    assert r_empty.status_code == 201
    assert r_empty.json()["extraction_status"] == "empty_pdf"
    assert r_empty.json()["summary"]["valid_rows"] == 0

    # 4. Scanned / image-only PDF
    r_scan = _upload(client, hdr, "scanned.pdf", _make_scanned_image_pdf(), "application/pdf")
    assert r_scan.status_code == 201
    assert r_scan.json()["summary"]["valid_rows"] == 0
    assert "ocr" in r_scan.json()["warning"].lower() or "scanned" in r_scan.json()["warning"].lower()

    # 5. Mixed PDF (page 1 text, page 2 scanned image)
    r_mixed = _upload(client, hdr, "mixed.pdf", _make_mixed_pdf(), "application/pdf")
    assert r_mixed.status_code == 201
    pm = r_mixed.json()
    assert pm["summary"]["valid_rows"] == 1
    assert pm["extraction_status"] == "partial"
    assert "page(s) 2" in (pm["warning"] or "").lower()

    # 6. Password-protected PDF
    r_pw = _upload(client, hdr, "locked.pdf", _make_password_protected_pdf(), "application/pdf")
    assert r_pw.status_code == 201
    assert r_pw.json()["extraction_status"] == "password_protected"
    assert "password" in r_pw.json()["warning"].lower()

    # 7. Unrecognized readable PDF layout
    r_unrec = _upload(client, hdr, "roadmap.pdf", _make_unrecognized_pdf(), "application/pdf")
    assert r_unrec.status_code == 201
    assert r_unrec.json()["extraction_status"] == "unsupported_format"
    assert r_unrec.json()["summary"]["valid_rows"] == 0
    assert "not recognized" in r_unrec.json()["warning"].lower()


# ---------------------------------------------------------------------------
# D. Duplicate Detection, Identical Genuine Rows, Cancel, Isolation & Path Traversal
# ---------------------------------------------------------------------------

def test_dedup_identical_genuine_rows_and_different_dates(client):
    hdr = _register_user(client, "dedup.user@example.com", "Dedup Tester")
    csv_data = (
        "Date,Description,Debit,Credit\n"
        "2026-10-01,Metro Card Topup,100.00,\n"
        "2026-10-01,Metro Card Topup,100.00,\n"
        "2026-10-02,Metro Card Topup,100.00,\n"
        "2026-10-03,Zero Row,0.00,\n"
    ).encode("utf-8")

    up1 = _upload(client, hdr, "metro.csv", csv_data, "text/csv")
    assert up1.status_code == 201
    p1 = up1.json()
    # Two identical rows on Oct 1 + one on Oct 2 are ALL valid & non-duplicate; zero row rejected
    assert p1["summary"]["valid_rows"] == 3
    assert p1["summary"]["duplicate_rows"] == 0
    assert p1["summary"]["rejected_rows"] == 1

    conf1 = _confirm_selected(client, hdr, p1)
    assert conf1.status_code == 200
    assert conf1.json()["imported_count"] == 3

    # Upload SAME CSV again -> all 3 flagged as duplicates
    up2 = _upload(client, hdr, "metro.csv", csv_data, "text/csv")
    assert up2.status_code == 201
    assert up2.json()["summary"]["duplicate_rows"] == 3


def test_csv_header_promotion_cancel_isolation_and_path_traversal(client):
    alice = _register_user(client, "alice.imp@example.com", "Alice Import")
    bob = _register_user(client, "bob.imp@example.com", "Bob Import")

    # CSV with metadata rows above header + reference ID column
    csv_data = (
        "Account Holder: Demo\n"
        "Period: Oct 2026\n"
        "Date,Narration,Debit,Credit,Ref No\n"
        "01-10-2026,Zepto Groceries,850.00,,UTR11223344\n"
    ).encode("utf-8")

    # Path traversal filename attempt -> safely sanitized
    up = _upload(client, alice, "../../evil_stmt.csv", csv_data, "text/csv")
    assert up.status_code == 201
    stmt_id = up.json()["statement_id"]
    assert ".." not in up.json()["original_filename"]

    # Bob CANNOT access, re-preview, confirm, or delete Alice's statement
    assert client.post("/api/imports/preview", headers=bob, json={"statement_id": stmt_id}).status_code == 404
    assert client.post("/api/imports/confirm", headers=bob, json={"statement_id": stmt_id, "rows": []}).status_code == 404
    assert client.delete(f"/api/imports/statements/{stmt_id}", headers=bob).status_code == 404

    # Cancel import saves 0 transactions
    cancel_res = client.post("/api/imports/confirm", headers=alice, json={
        "statement_id": stmt_id,
        "rows": [],
        "cancel": True,
    })
    assert cancel_res.status_code == 200
    assert cancel_res.json()["imported_count"] == 0

    # XLSX import regression
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Description", "Debit", "Credit", "Reference"])
    ws.append([date.today().isoformat(), "Spotify Premium", "119.00", "", "REF99887766"])
    buf = io.BytesIO()
    wb.save(buf)
    up_x = _upload(
        client, alice, "stmt.xlsx", buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert up_x.status_code == 201
    assert up_x.json()["rows"][0]["suggested_category_name"] == "Subscriptions"
    assert up_x.json()["rows"][0]["reference_id"] == "REF99887766"
