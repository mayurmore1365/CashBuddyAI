"""Financial reports and CSV/PDF export service."""

from collections import defaultdict
import csv
from datetime import date, timedelta
from decimal import Decimal
import io
from typing import Optional
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.finance import Budget, Transaction
from app.models.recurring import Subscription
from app.services.recurring_service import monthly_equivalent
from app.utils.money import format_inr, safe_float_for_chart, to_decimal


def resolve_report_range(period: str, start_date: Optional[date] = None, end_date: Optional[date] = None):
    today = date.today()
    if period == "custom" and start_date and end_date:
        return start_date, end_date, f"{start_date.isoformat()} to {end_date.isoformat()}"
    if period == "weekly":
        s = today - timedelta(days=6)
        return s, today, f"Weekly Report ({s.strftime('%d %b')} - {today.strftime('%d %b %Y')})"
    if period == "quarterly":
        q_start_month = ((today.month - 1) // 3) * 3 + 1
        s = date(today.year, q_start_month, 1)
        return s, today, f"Quarterly Report (Q{((today.month - 1) // 3) + 1} {today.year})"
    if period == "yearly":
        s = date(today.year, 1, 1)
        return s, today, f"Yearly Report ({today.year})"
    # monthly default
    s = date(today.year, today.month, 1)
    return s, today, f"Monthly Report ({today.strftime('%B %Y')})"


def build_report_data(
    db: Session,
    user_id: UUID,
    period: str = "monthly",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    s_date, e_date, label = resolve_report_range(period, start_date, end_date)
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= s_date,
            Transaction.transaction_date <= e_date,
        )
        .order_by(Transaction.transaction_date.desc())
        .all()
    )

    total_income = Decimal("0.00")
    total_expenses = Decimal("0.00")
    cat_expenses = defaultdict(lambda: Decimal("0.00"))
    cat_income = defaultdict(lambda: Decimal("0.00"))

    for t in txs:
        cat_name = t.category.name if t.category else "Uncategorized"
        if t.transaction_type == "income":
            total_income += to_decimal(t.amount)
            cat_income[cat_name] += to_decimal(t.amount)
        else:
            total_expenses += to_decimal(t.amount)
            cat_expenses[cat_name] += to_decimal(t.amount)

    net_savings = total_income - total_expenses
    savings_rate = (net_savings / total_income * Decimal("100")) if total_income > 0 else Decimal("0.00")

    # Budget performance for current month
    today = date.today()
    budgets = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == today.month, Budget.year == today.year).all()
    budget_perf = []
    for b in budgets:
        cname = b.category.name if b.category else "Category"
        spent = cat_expenses.get(cname, Decimal("0.00"))
        util = (spent / b.amount * Decimal("100")) if b.amount > 0 else Decimal("0.00")
        budget_perf.append({
            "category": cname,
            "budget": safe_float_for_chart(b.amount),
            "spent": safe_float_for_chart(spent),
            "utilization_pct": safe_float_for_chart(util),
        })

    subs = db.query(Subscription).filter(Subscription.user_id == user_id, Subscription.status == "active").all()
    monthly_sub_total = sum((monthly_equivalent(s.amount, s.frequency) for s in subs), Decimal("0.00"))

    return {
        "period": period,
        "label": label,
        "start_date": s_date.isoformat(),
        "end_date": e_date.isoformat(),
        "total_income": safe_float_for_chart(total_income),
        "total_expenses": safe_float_for_chart(total_expenses),
        "net_savings": safe_float_for_chart(net_savings),
        "savings_rate": safe_float_for_chart(savings_rate),
        "transaction_count": len(txs),
        "category_breakdown": [
            {"category": k, "amount": safe_float_for_chart(v)}
            for k, v in sorted(cat_expenses.items(), key=lambda x: x[1], reverse=True)
        ],
        "income_breakdown": [
            {"category": k, "amount": safe_float_for_chart(v)}
            for k, v in sorted(cat_income.items(), key=lambda x: x[1], reverse=True)
        ],
        "budget_performance": budget_perf,
        "active_subscriptions_count": len(subs),
        "monthly_recurring_total": safe_float_for_chart(monthly_sub_total),
        "transactions": [
            {
                "date": t.transaction_date.isoformat(),
                "title": t.title,
                "category": t.category.name if t.category else "Uncategorized",
                "type": t.transaction_type,
                "amount": safe_float_for_chart(t.amount),
                "payment_method": t.payment_method or "",
                "merchant": t.merchant or "",
            }
            for t in txs
        ],
    }


def generate_csv_export(db: Session, user_id: UUID, period: str = "monthly", start_date: Optional[date] = None, end_date: Optional[date] = None) -> str:
    report = build_report_data(db, user_id, period, start_date, end_date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Title", "Merchant", "Category", "Type", "Amount (INR)", "Payment Method"])
    for t in report["transactions"]:
        writer.writerow([
            t["date"], t["title"], t["merchant"], t["category"],
            t["type"].capitalize(), f"{t['amount']:.2f}", t["payment_method"],
        ])
    return buf.getvalue()


def generate_pdf_export(db: Session, user_id: UUID, user_name: str, period: str = "monthly", start_date: Optional[date] = None, end_date: Optional[date] = None) -> bytes:
    report = build_report_data(db, user_id, period, start_date, end_date)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=1.5 * cm, leftMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCB", parent=styles["Heading1"], textColor=colors.HexColor("#0f172a"), fontSize=18, spaceAfter=4)
    sub_style = ParagraphStyle("SubCB", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=10, spaceAfter=14)
    sec_style = ParagraphStyle("SecCB", parent=styles["Heading2"], textColor=colors.HexColor("#1e3a8a"), fontSize=12, spaceBefore=12, spaceAfter=6)

    elements = [
        Paragraph("CashBuddy AI — Financial Report", title_style),
        Paragraph(f"{report['label']}  |  Prepared for {user_name}", sub_style),
    ]

    # Summary Table
    summary_data = [
        ["Total Income", "Total Expenses", "Net Savings", "Savings Rate"],
        [
            format_inr(to_decimal(report["total_income"])),
            format_inr(to_decimal(report["total_expenses"])),
            format_inr(to_decimal(report["net_savings"])),
            f"{report['savings_rate']:.1f}%",
        ],
    ]
    t_sum = Table(summary_data, colWidths=[4.4 * cm] * 4)
    t_sum.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(t_sum)

    # Category Breakdown
    if report["category_breakdown"]:
        elements.append(Paragraph("Category-wise Spending", sec_style))
        cat_rows = [["Category", "Amount (INR)"]]
        for item in report["category_breakdown"]:
            cat_rows.append([item["category"], format_inr(to_decimal(item["amount"]))])
        t_cat = Table(cat_rows, colWidths=[11 * cm, 6.6 * cm])
        t_cat.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        elements.append(t_cat)

    # Recent Transactions (up to 40 in PDF)
    if report["transactions"]:
        elements.append(Paragraph(f"Transactions ({min(len(report['transactions']), 40)} of {len(report['transactions'])})", sec_style))
        tx_rows = [["Date", "Title", "Category", "Type", "Amount"]]
        for tx in report["transactions"][:40]:
            tx_rows.append([
                tx["date"],
                tx["title"][:32],
                tx["category"][:18],
                tx["type"].capitalize(),
                format_inr(to_decimal(tx["amount"])),
            ])
        t_tx = Table(tx_rows, colWidths=[2.6 * cm, 5.8 * cm, 3.4 * cm, 2.2 * cm, 3.6 * cm])
        t_tx.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("ALIGN", (4, 0), (4, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_tx)

    elements.append(Spacer(1, 16))
    elements.append(Paragraph(
        "Generated by CashBuddy AI. Figures reflect user-recorded and imported transactions. For personal planning purposes only.",
        ParagraphStyle("FootCB", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#64748b")),
    ))

    doc.build(elements)
    return buf.getvalue()
