"""Core financial intelligence engine: Dashboard, Safe-to-Spend, Health Score, and What-If Simulator."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import calendar
from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models.finance import Budget, SavingsGoal, Transaction
from app.models.intelligence import FinancialHealthScore
from app.models.recurring import ScheduledPayment, Subscription
from app.models.user import UserPreference, UserProfile
from app.services.recurring_service import monthly_equivalent
from app.utils.defaults import DEFAULT_ESSENTIAL_CATEGORIES, DEFAULT_HEALTH_SCORE_WEIGHTS
from app.utils.money import format_inr, safe_float_for_chart, to_decimal


def _month_bounds(year: int, month: int):
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _prev_month(year: int, month: int):
    if month == 1:
        return year - 1, 12
    return year, month - 1


def get_period_totals(db: Session, user_id: UUID, start_date: date, end_date: date) -> Dict[str, Decimal]:
    rows = (
        db.query(Transaction.transaction_type, func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Transaction.transaction_type)
        .all()
    )
    inc = Decimal("0.00")
    exp = Decimal("0.00")
    for tx_type, total in rows:
        if tx_type == "income":
            inc = to_decimal(total)
        elif tx_type == "expense":
            exp = to_decimal(total)
    return {"income": inc, "expenses": exp, "savings": inc - exp}


def _resolve_period(year: Optional[int] = None, month: Optional[int] = None):
    today = date.today()
    sel_year = year if year is not None else today.year
    sel_month = month if month is not None else today.month
    sel_date = date(sel_year, sel_month, 1)
    is_current_month = (sel_year == today.year and sel_month == today.month)
    return sel_year, sel_month, sel_date, is_current_month, today


def get_dashboard_summary(
    db: Session,
    user_id: UUID,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> dict:
    sel_year, sel_month, sel_date, _is_curr, _today = _resolve_period(year, month)
    m_start, m_end = _month_bounds(sel_year, sel_month)
    p_year, p_month = _prev_month(sel_year, sel_month)
    pm_start, pm_end = _month_bounds(p_year, p_month)

    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    current_balance = to_decimal(profile.current_balance) if profile else Decimal("0.00")
    savings_target = to_decimal(profile.monthly_savings_target) if profile else Decimal("0.00")

    curr = get_period_totals(db, user_id, m_start, m_end)
    prev = get_period_totals(db, user_id, pm_start, pm_end)

    monthly_income = curr["income"]
    monthly_expenses = curr["expenses"]
    monthly_savings = monthly_income - monthly_expenses
    savings_rate = (
        (monthly_savings / monthly_income * Decimal("100"))
        if monthly_income > 0
        else Decimal("0.00")
    )

    budgets = (
        db.query(Budget)
        .filter(Budget.user_id == user_id, Budget.month == sel_month, Budget.year == sel_year)
        .all()
    )
    total_budget = sum((to_decimal(b.amount) for b in budgets), Decimal("0.00"))
    spent_budget_cats = Decimal("0.00")
    if budgets:
        cat_ids = [b.category_id for b in budgets]
        spent_val = (
            db.query(func.coalesce(func.sum(Transaction.amount), 0))
            .filter(
                Transaction.user_id == user_id,
                Transaction.transaction_type == "expense",
                Transaction.category_id.in_(cat_ids),
                Transaction.transaction_date >= m_start,
                Transaction.transaction_date <= m_end,
            )
            .scalar()
        )
        spent_budget_cats = to_decimal(spent_val)
    remaining_budget = max(Decimal("0.00"), total_budget - spent_budget_cats) if total_budget > 0 else Decimal("0.00")

    tx_count = db.query(func.count(Transaction.id)).filter(Transaction.user_id == user_id).scalar() or 0
    review_count = (
        db.query(func.count(Transaction.id))
        .filter(Transaction.user_id == user_id, Transaction.needs_review.is_(True))
        .scalar()
        or 0
    )

    expense_change_pct = None
    if prev["expenses"] > 0:
        expense_change_pct = safe_float_for_chart((monthly_expenses - prev["expenses"]) / prev["expenses"] * Decimal("100"))

    return {
        "current_balance": safe_float_for_chart(current_balance),
        "monthly_income": safe_float_for_chart(monthly_income),
        "monthly_expenses": safe_float_for_chart(monthly_expenses),
        "monthly_savings": safe_float_for_chart(monthly_savings),
        "savings_rate": safe_float_for_chart(savings_rate),
        "savings_target": safe_float_for_chart(savings_target),
        "total_budget": safe_float_for_chart(total_budget),
        "remaining_budget": safe_float_for_chart(remaining_budget),
        "previous_month_income": safe_float_for_chart(prev["income"]),
        "previous_month_expenses": safe_float_for_chart(prev["expenses"]),
        "expense_change_pct": expense_change_pct,
        "transaction_count": tx_count,
        "review_inbox_count": review_count,
        "has_transactions": tx_count > 0,
        "selected_year": sel_year,
        "selected_month": sel_month,
        "period_label": sel_date.strftime("%B %Y"),
    }


def get_dashboard_charts(
    db: Session,
    user_id: UUID,
    months: int = 6,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> dict:
    sel_year, sel_month, _sel_date, is_current_month, today = _resolve_period(year, month)
    m_start, m_end = _month_bounds(sel_year, sel_month)

    # 1. Income vs Expenses & Monthly Spending Trend (N months ending at selected month)
    monthly_series = []
    y, m = sel_year, sel_month
    periods = []
    for _ in range(months):
        periods.append((y, m))
        y, m = _prev_month(y, m)
    periods.reverse()

    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    savings_target = to_decimal(profile.monthly_savings_target) if profile else Decimal("0.00")

    for py, pm in periods:
        s_d, e_d = _month_bounds(py, pm)
        totals = get_period_totals(db, user_id, s_d, e_d)
        label = date(py, pm, 1).strftime("%b %y")
        monthly_series.append({
            "month": label,
            "income": safe_float_for_chart(totals["income"]),
            "expenses": safe_float_for_chart(totals["expenses"]),
            "savings": safe_float_for_chart(totals["savings"]),
            "target": safe_float_for_chart(savings_target),
        })

    # 2. Category Spending Breakdown (selected month)
    cat_txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= m_start,
            Transaction.transaction_date <= m_end,
        )
        .all()
    )
    cat_totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    cat_colors: Dict[str, str] = {}
    for t in cat_txs:
        name = t.category.name if t.category else "Uncategorized"
        cat_totals[name] += to_decimal(t.amount)
        cat_colors[name] = t.category.color if (t.category and t.category.color) else "#64748b"

    spending_breakdown = [
        {"name": name, "value": safe_float_for_chart(val), "color": cat_colors[name]}
        for name, val in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
    ]

    # 3. Daily Cash Flow Trend (last 30 days for current month; full calendar month for past months)
    if is_current_month:
        trend_start = today - timedelta(days=29)
        trend_end = today
    else:
        trend_start = m_start
        trend_end = m_end
    trend_days = (trend_end - trend_start).days + 1

    recent_txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= trend_start,
            Transaction.transaction_date <= trend_end,
        )
        .all()
    )
    daily_inc: Dict[date, Decimal] = defaultdict(lambda: Decimal("0.00"))
    daily_exp: Dict[date, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for t in recent_txs:
        if t.transaction_type == "income":
            daily_inc[t.transaction_date] += to_decimal(t.amount)
        else:
            daily_exp[t.transaction_date] += to_decimal(t.amount)

    cash_flow_trend = []
    for i in range(trend_days):
        d = trend_start + timedelta(days=i)
        inc = daily_inc[d]
        exp = daily_exp[d]
        cash_flow_trend.append({
            "date": d.strftime("%d %b"),
            "income": safe_float_for_chart(inc),
            "expenses": safe_float_for_chart(exp),
            "net": safe_float_for_chart(inc - exp),
        })

    return {
        "income_vs_expenses": monthly_series,
        "spending_breakdown": spending_breakdown,
        "cash_flow_trend": cash_flow_trend,
        "savings_progress": monthly_series[-3:],
    }


def generate_personalized_insights(
    db: Session,
    user_id: UUID,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> List[dict]:
    """Generate factual insights strictly from the authenticated user's database records."""
    sel_year, sel_month, sel_date, is_current_month, today = _resolve_period(year, month)
    m_start, m_end = _month_bounds(sel_year, sel_month)
    py, pm = _prev_month(sel_year, sel_month)
    pm_start, pm_end = _month_bounds(py, pm)
    period_phrase = "this month" if is_current_month else f"in {sel_date.strftime('%B %Y')}"
    prev_phrase = "last month" if is_current_month else f"in {date(py, pm, 1).strftime('%B %Y')}"

    insights = []
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()

    # Check if user has transactions
    curr_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.transaction_date >= m_start, Transaction.transaction_date <= m_end)
        .all()
    )
    prev_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.transaction_date >= pm_start, Transaction.transaction_date <= pm_end)
        .all()
    )

    if not curr_txs and not prev_txs:
        if not is_current_month:
            return [{
                "type": "no_data",
                "severity": "info",
                "title": f"No transactions recorded {period_phrase}",
                "message": f"Select another month or import a statement covering {sel_date.strftime('%B %Y')} to view monthly insights.",
            }]
        return [{
            "type": "onboarding",
            "severity": "info",
            "title": "Add your first transactions",
            "message": "Record expenses manually or import a CSV/XLSX/PDF bank statement to unlock personalized spending insights and predictions.",
        }]

    # Category comparison vs previous month
    curr_by_cat: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    prev_by_cat: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for t in curr_txs:
        if t.transaction_type == "expense":
            curr_by_cat[t.category.name if t.category else "Other"] += to_decimal(t.amount)
    for t in prev_txs:
        if t.transaction_type == "expense":
            prev_by_cat[t.category.name if t.category else "Other"] += to_decimal(t.amount)

    for cat_name, cur_amt in sorted(curr_by_cat.items(), key=lambda x: x[1], reverse=True):
        prev_amt = prev_by_cat.get(cat_name, Decimal("0.00"))
        if prev_amt > 0 and cur_amt > prev_amt * Decimal("1.15"):
            pct_up = (cur_amt - prev_amt) / prev_amt * Decimal("100")
            insights.append({
                "type": "spending_increase",
                "severity": "warning",
                "title": f"{cat_name} spending is up {pct_up:.0f}%",
                "message": f"You spent {format_inr(cur_amt)} on {cat_name} {period_phrase} vs {format_inr(prev_amt)} {prev_phrase}.",
            })
            if len(insights) >= 2:
                break

    # Savings target progress
    totals = get_period_totals(db, user_id, m_start, m_end)
    savings_target = to_decimal(profile.monthly_savings_target) if profile else Decimal("0.00")
    if savings_target > 0:
        if totals["savings"] >= savings_target:
            insights.append({
                "type": "savings_goal",
                "severity": "success",
                "title": "Monthly savings target achieved",
                "message": f"Your net savings {period_phrase} ({format_inr(totals['savings'])}) meet your {format_inr(savings_target)} target.",
            })
        elif totals["savings"] >= savings_target * Decimal("0.7"):
            gap = savings_target - totals["savings"]
            insights.append({
                "type": "savings_goal",
                "severity": "info",
                "title": "Close to your savings target",
                "message": f"You are {format_inr(gap)} away from your {format_inr(savings_target)} monthly savings target.",
            })

    # Upcoming recurring payments in next 7 days (relevant for current month view only)
    if is_current_month:
        soon = today + timedelta(days=7)
        upcoming_subs = (
            db.query(Subscription)
            .filter(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                Subscription.next_due_date >= today,
                Subscription.next_due_date <= soon,
            )
            .all()
        )
        if upcoming_subs:
            total_due = sum((to_decimal(s.amount) for s in upcoming_subs), Decimal("0.00"))
            insights.append({
                "type": "recurring_due",
                "severity": "info",
                "title": f"{len(upcoming_subs)} recurring payment{'s' if len(upcoming_subs) > 1 else ''} due soon",
                "message": f"Upcoming subscriptions/bills total {format_inr(total_due)} over the next 7 days.",
            })

    # Review inbox reminder
    review_count = (
        db.query(func.count(Transaction.id))
        .filter(Transaction.user_id == user_id, Transaction.needs_review.is_(True))
        .scalar()
        or 0
    )
    if review_count > 0:
        insights.append({
            "type": "review_needed",
            "severity": "info",
            "title": f"{review_count} transaction{'s' if review_count > 1 else ''} need category review",
            "message": "Reviewing uncertain categories improves CashBuddy's ML categorization accuracy.",
        })

    if not insights and curr_by_cat:
        top_cat, top_val = max(curr_by_cat.items(), key=lambda x: x[1])
        insights.append({
            "type": "top_category",
            "severity": "info",
            "title": f"Top expense category: {top_cat}",
            "message": f"{top_cat} accounts for {format_inr(top_val)} of your recorded spending {period_phrase}.",
        })

    return insights[:5]


def calculate_safe_to_spend(db: Session, user_id: UUID) -> dict:
    """Estimate Safe-to-Spend without double counting commitments or subscriptions."""
    today = date.today()
    m_start, m_end = _month_bounds(today.year, today.month)
    days_left = max(1, (m_end - today).days + 1)

    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()

    current_balance = to_decimal(profile.current_balance) if profile else Decimal("0.00")
    savings_target = to_decimal(profile.monthly_savings_target) if profile else Decimal("0.00")
    essential_cats = set(
        c.lower() for c in ((prefs.essential_categories if prefs and prefs.essential_categories else DEFAULT_ESSENTIAL_CATEGORIES))
    )

    # Upcoming active subscriptions / recurring payments due through end of month
    upcoming_subs = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.next_due_date >= today,
            Subscription.next_due_date <= m_end,
        )
        .all()
    )
    recurring_reserved = sum((to_decimal(s.amount) for s in upcoming_subs), Decimal("0.00"))
    sub_ids_counted = {s.id for s in upcoming_subs}

    # Additional scheduled payments NOT linked to already-counted subscriptions
    extra_scheduled = (
        db.query(ScheduledPayment)
        .filter(
            ScheduledPayment.user_id == user_id,
            ScheduledPayment.status == "scheduled",
            ScheduledPayment.due_date >= today,
            ScheduledPayment.due_date <= m_end,
        )
        .all()
    )
    for sp in extra_scheduled:
        if sp.subscription_id not in sub_ids_counted:
            recurring_reserved += to_decimal(sp.amount)

    # Remaining essential budgets (only the unspent portion, never double counting recurring categories)
    budgets = (
        db.query(Budget)
        .filter(Budget.user_id == user_id, Budget.month == today.month, Budget.year == today.year)
        .all()
    )
    essential_budget_reserved = Decimal("0.00")
    discretionary_budget_reserved = Decimal("0.00")
    for b in budgets:
        cat_name = b.category.name.lower() if b.category else ""
        is_ess = b.is_essential or cat_name in essential_cats
        spent = to_decimal(
            db.query(func.coalesce(func.sum(Transaction.amount), 0))
            .filter(
                Transaction.user_id == user_id,
                Transaction.category_id == b.category_id,
                Transaction.transaction_type == "expense",
                Transaction.transaction_date >= m_start,
                Transaction.transaction_date <= m_end,
            )
            .scalar()
        )
        rem = max(Decimal("0.00"), to_decimal(b.amount) - spent)
        if is_ess:
            essential_budget_reserved += rem
        else:
            discretionary_budget_reserved += rem

    # Remaining monthly savings target after current month net savings
    curr = get_period_totals(db, user_id, m_start, m_end)
    savings_reserved = max(Decimal("0.00"), savings_target - max(Decimal("0.00"), curr["savings"]))

    # Onboarding commitments that don't already have a budget or subscription entry
    onboarding_commitments_reserved = Decimal("0.00")
    if profile and profile.commitments_json and not budgets:
        onboarding_commitments_reserved = sum(
            (to_decimal(v) for v in profile.commitments_json.values()), Decimal("0.00")
        ) * Decimal(str(min(days_left, 30) / 30))

    total_reserved = recurring_reserved + essential_budget_reserved + savings_reserved + onboarding_commitments_reserved
    safe_amount = current_balance - total_reserved
    daily_limit = (safe_amount / Decimal(days_left)) if safe_amount > 0 else Decimal("0.00")

    return {
        "current_balance": safe_float_for_chart(current_balance),
        "safe_to_spend": safe_float_for_chart(safe_amount),
        "suggested_daily_limit": safe_float_for_chart(daily_limit),
        "days_remaining_in_month": days_left,
        "reserved_breakdown": {
            "upcoming_recurring_payments": safe_float_for_chart(recurring_reserved),
            "remaining_essential_budgets": safe_float_for_chart(essential_budget_reserved),
            "remaining_savings_target": safe_float_for_chart(savings_reserved),
            "estimated_commitments": safe_float_for_chart(onboarding_commitments_reserved),
        },
        "total_reserved": safe_float_for_chart(total_reserved),
        "discretionary_budgets_remaining": safe_float_for_chart(discretionary_budget_reserved),
        "essential_categories": sorted(list(essential_cats)),
        "disclaimer": "Safe-to-Spend is an educational estimate based on your recorded balance, budgets, savings target, and upcoming bills.",
    }


def calculate_financial_health_score(db: Session, user_id: UUID, persist: bool = True) -> dict:
    """Transparent 0–100 educational Financial Health Score (not a credit score)."""
    today = date.today()
    m_start, m_end = _month_bounds(today.year, today.month)
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()

    weights = DEFAULT_HEALTH_SCORE_WEIGHTS.copy()
    if prefs and prefs.health_score_weights:
        if sum(prefs.health_score_weights.values()) == 100:
            weights = dict(prefs.health_score_weights)

    tx_count = db.query(func.count(Transaction.id)).filter(Transaction.user_id == user_id).scalar() or 0
    curr = get_period_totals(db, user_id, m_start, m_end)
    monthly_income = curr["income"] if curr["income"] > 0 else (to_decimal(profile.monthly_income) if profile else Decimal("0.00"))
    monthly_expenses = curr["expenses"]

    components = {}
    recommendations = []
    available_weight = 0
    weighted_sum = 0.0

    # 1. Savings Rate (target >= 20% = 100)
    if monthly_income > 0 and tx_count > 0:
        sr = float((monthly_income - monthly_expenses) / monthly_income * Decimal("100"))
        score = max(0.0, min(100.0, (sr / 25.0) * 100.0))
        components["savings_rate"] = {"label": "Savings Rate", "score": round(score, 1), "weight": weights["savings_rate"], "available": True, "detail": f"{sr:.1f}% savings rate this month"}
        weighted_sum += score * weights["savings_rate"]
        available_weight += weights["savings_rate"]
        if sr < 15:
            recommendations.append("Try raising your savings rate toward 20% by setting category budgets on discretionary spending.")
    else:
        components["savings_rate"] = {"label": "Savings Rate", "score": None, "weight": weights["savings_rate"], "available": False, "detail": "Add income and expense transactions to evaluate."}

    # 2. Budget Discipline
    budgets = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == today.month, Budget.year == today.year).all()
    if budgets:
        on_track_scores = []
        for b in budgets:
            spent = to_decimal(
                db.query(func.coalesce(func.sum(Transaction.amount), 0))
                .filter(
                    Transaction.user_id == user_id,
                    Transaction.category_id == b.category_id,
                    Transaction.transaction_type == "expense",
                    Transaction.transaction_date >= m_start,
                    Transaction.transaction_date <= m_end,
                )
                .scalar()
            )
            util = float(spent / b.amount * Decimal("100")) if b.amount > 0 else 0.0
            if util <= 80:
                on_track_scores.append(100.0)
            elif util <= 100:
                on_track_scores.append(75.0)
            else:
                on_track_scores.append(max(10.0, 100.0 - (util - 100.0) * 1.5))
        score = sum(on_track_scores) / len(on_track_scores)
        components["budget_discipline"] = {"label": "Budget Discipline", "score": round(score, 1), "weight": weights["budget_discipline"], "available": True, "detail": f"{len(budgets)} active monthly budget(s)"}
        weighted_sum += score * weights["budget_discipline"]
        available_weight += weights["budget_discipline"]
        if score < 70:
            recommendations.append("One or more budgets are near or over their limit. Review high-utilization categories.")
    else:
        components["budget_discipline"] = {"label": "Budget Discipline", "score": None, "weight": weights["budget_discipline"], "available": False, "detail": "Create monthly budgets to track budget discipline."}

    # 3. Expense Stability (last 3 months variance)
    monthly_exps = []
    y, m = today.year, today.month
    for _ in range(3):
        s_d, e_d = _month_bounds(y, m)
        t = get_period_totals(db, user_id, s_d, e_d)["expenses"]
        if t > 0:
            monthly_exps.append(float(t))
        y, m = _prev_month(y, m)
    if len(monthly_exps) >= 2:
        mean_e = sum(monthly_exps) / len(monthly_exps)
        variance = sum((x - mean_e) ** 2 for x in monthly_exps) / len(monthly_exps)
        cv = (variance ** 0.5) / mean_e if mean_e > 0 else 0.0
        score = max(20.0, min(100.0, 100.0 - cv * 100.0))
        components["expense_stability"] = {"label": "Expense Stability", "score": round(score, 1), "weight": weights["expense_stability"], "available": True, "detail": f"Variation index: {cv:.2f}"}
        weighted_sum += score * weights["expense_stability"]
        available_weight += weights["expense_stability"]
        if score < 65:
            recommendations.append("Your monthly expenses swing significantly. Planning larger purchases ahead can smooth cash flow.")
    else:
        components["expense_stability"] = {"label": "Expense Stability", "score": None, "weight": weights["expense_stability"], "available": False, "detail": "Needs 2+ months of expense data."}

    # 4. Recurring Payment Burden
    subs = db.query(Subscription).filter(Subscription.user_id == user_id, Subscription.status == "active").all()
    if monthly_income > 0:
        monthly_subs = sum((monthly_equivalent(s.amount, s.frequency) for s in subs), Decimal("0.00"))
        ratio = float(monthly_subs / monthly_income * Decimal("100"))
        score = 100.0 if ratio <= 15 else max(10.0, 100.0 - (ratio - 15.0) * 2.5)
        components["recurring_burden"] = {"label": "Recurring Payment Burden", "score": round(score, 1), "weight": weights["recurring_burden"], "available": True, "detail": f"{ratio:.1f}% of income on subscriptions"}
        weighted_sum += score * weights["recurring_burden"]
        available_weight += weights["recurring_burden"]
        if ratio > 25:
            recommendations.append("Recurring commitments exceed 25% of monthly income. Audit unused subscriptions.")
    else:
        components["recurring_burden"] = {"label": "Recurring Payment Burden", "score": None, "weight": weights["recurring_burden"], "available": False, "detail": "Set monthly income to evaluate recurring burden."}

    # 5. Cash Flow Stability
    if monthly_income > 0 or monthly_expenses > 0:
        net = float(monthly_income - monthly_expenses)
        score = 90.0 if net > 0 else (60.0 if net == 0 else max(15.0, 50.0 + (net / max(float(monthly_income), 1.0)) * 50.0))
        components["cash_flow_stability"] = {"label": "Cash Flow Stability", "score": round(score, 1), "weight": weights["cash_flow_stability"], "available": True, "detail": "Positive monthly cash flow" if net > 0 else "Negative monthly cash flow"}
        weighted_sum += score * weights["cash_flow_stability"]
        available_weight += weights["cash_flow_stability"]
    else:
        components["cash_flow_stability"] = {"label": "Cash Flow Stability", "score": None, "weight": weights["cash_flow_stability"], "available": False, "detail": "Add transactions to evaluate cash flow."}

    # 6. Emergency Savings Progress
    bal = to_decimal(profile.current_balance) if profile else Decimal("0.00")
    em_target = to_decimal(profile.emergency_fund_target) if profile and profile.emergency_fund_target > 0 else (monthly_expenses * Decimal("3") if monthly_expenses > 0 else Decimal("0.00"))
    if em_target > 0:
        pct = float(bal / em_target * Decimal("100"))
        score = max(0.0, min(100.0, pct))
        components["emergency_savings"] = {"label": "Emergency Savings", "score": round(score, 1), "weight": weights["emergency_savings"], "available": True, "detail": f"{min(pct, 100):.0f}% of emergency reserve target"}
        weighted_sum += score * weights["emergency_savings"]
        available_weight += weights["emergency_savings"]
        if pct < 50:
            recommendations.append("Build your emergency reserve toward at least 3 months of essential expenses.")
    else:
        components["emergency_savings"] = {"label": "Emergency Savings", "score": None, "weight": weights["emergency_savings"], "available": False, "detail": "Set an emergency fund target or record expenses."}

    has_sufficient_data = available_weight >= 30
    if has_sufficient_data:
        overall = round(weighted_sum / available_weight, 1)
    else:
        overall = 0.0
        recommendations.insert(0, "Add more transactions, budgets, and income details so CashBuddy can compute your full Financial Health Score.")

    if not has_sufficient_data:
        band = "Insufficient Data"
    elif overall >= 80:
        band = "Strong"
    elif overall >= 60:
        band = "Good"
    elif overall >= 40:
        band = "Needs Improvement"
    else:
        band = "At Risk"

    if persist and has_sufficient_data:
        latest = (
            db.query(FinancialHealthScore)
            .filter(FinancialHealthScore.user_id == user_id)
            .order_by(FinancialHealthScore.calculated_at.desc())
            .first()
        )
        if not latest or (utcnow() - latest.calculated_at.replace(tzinfo=utcnow().tzinfo)).days >= 1 or abs(float(latest.overall_score) - overall) >= 1.0:
            db.add(
                FinancialHealthScore(
                    user_id=user_id,
                    overall_score=Decimal(str(overall)),
                    band=band,
                    has_sufficient_data=has_sufficient_data,
                    components_json=components,
                    weights_json=weights,
                    recommendations_json=recommendations,
                    calculated_at=utcnow(),
                )
            )
            db.commit()

    history = [
        {"date": h.calculated_at.strftime("%d %b"), "score": float(h.overall_score), "band": h.band}
        for h in db.query(FinancialHealthScore)
        .filter(FinancialHealthScore.user_id == user_id)
        .order_by(FinancialHealthScore.calculated_at.desc())
        .limit(12)
        .all()
    ]
    history.reverse()

    return {
        "overall_score": overall,
        "band": band,
        "has_sufficient_data": has_sufficient_data,
        "components": components,
        "weights": weights,
        "recommendations": recommendations,
        "history": history,
        "disclaimer": "CashBuddy Financial Health Score is an educational wellness indicator based on your tracked data. It is not an official credit score, credit rating, or lending assessment.",
    }


def run_what_if_simulation(db: Session, user_id: UUID, req) -> dict:
    """Pure read-only hypothetical simulation — never modifies actual transactions or balances."""
    today = date.today()
    m_start, m_end = _month_bounds(today.year, today.month)
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()

    curr = get_period_totals(db, user_id, m_start, m_end)
    base_balance = to_decimal(profile.current_balance) if profile else Decimal("0.00")
    base_income = curr["income"] if curr["income"] > 0 else (to_decimal(profile.monthly_income) if profile else Decimal("0.00"))
    base_expenses = curr["expenses"]

    sim_income = base_income + to_decimal(req.monthly_income_delta)
    if req.income_change_pct != 0:
        sim_income = sim_income * (Decimal("1") + to_decimal(req.income_change_pct) / Decimal("100"))

    sub_savings = Decimal("0.00")
    if req.cancelled_subscription_ids:
        subs = (
            db.query(Subscription)
            .filter(
                Subscription.user_id == user_id,
                Subscription.id.in_(req.cancelled_subscription_ids),
            )
            .all()
        )
        sub_savings = sum((monthly_equivalent(s.amount, s.frequency) for s in subs), Decimal("0.00"))

    sim_expenses = max(
        Decimal("0.00"),
        base_expenses + to_decimal(req.monthly_expense_delta) - sub_savings - to_decimal(req.extra_monthly_savings),
    )

    base_monthly_savings = base_income - base_expenses
    sim_monthly_savings = sim_income - sim_expenses + to_decimal(req.extra_monthly_savings)
    # Wait: extra_monthly_savings reduces discretionary spend; net balance change equals sim_income - sim_expenses
    net_sim_flow = sim_income - sim_expenses

    one_time = to_decimal(req.one_time_expense)
    base_bal_track = base_balance
    sim_bal_track = base_balance - one_time

    projections = []
    for m_idx in range(1, req.horizon_months + 1):
        base_bal_track += base_monthly_savings
        sim_bal_track += net_sim_flow
        projections.append({
            "month": f"Month {m_idx}",
            "baseline_balance": safe_float_for_chart(base_bal_track),
            "simulated_balance": safe_float_for_chart(sim_bal_track),
            "difference": safe_float_for_chart(sim_bal_track - base_bal_track),
        })

    # Estimated score impact (savings-rate delta heuristic)
    base_sr = (base_monthly_savings / base_income * Decimal("100")) if base_income > 0 else Decimal("0")
    sim_sr = (net_sim_flow / sim_income * Decimal("100")) if sim_income > 0 else Decimal("0")
    est_score_delta = round(max(-25.0, min(25.0, float(sim_sr - base_sr) * 0.6)), 1)

    return {
        "is_hypothetical": True,
        "scenario_type": req.scenario_type,
        "label": req.label or "Hypothetical Financial Scenario",
        "horizon_months": req.horizon_months,
        "current": {
            "balance": safe_float_for_chart(base_balance),
            "monthly_income": safe_float_for_chart(base_income),
            "monthly_expenses": safe_float_for_chart(base_expenses),
            "monthly_savings": safe_float_for_chart(base_monthly_savings),
            "savings_rate": safe_float_for_chart(base_sr),
            "projected_end_balance": safe_float_for_chart(base_bal_track),
        },
        "simulated": {
            "balance_after_one_time": safe_float_for_chart(base_balance - one_time),
            "monthly_income": safe_float_for_chart(sim_income),
            "monthly_expenses": safe_float_for_chart(sim_expenses),
            "monthly_savings": safe_float_for_chart(net_sim_flow),
            "savings_rate": safe_float_for_chart(sim_sr),
            "projected_end_balance": safe_float_for_chart(sim_bal_track),
            "cancelled_subscriptions_monthly_saving": safe_float_for_chart(sub_savings),
        },
        "difference": {
            "monthly_savings_diff": safe_float_for_chart(net_sim_flow - base_monthly_savings),
            "projected_balance_diff": safe_float_for_chart(sim_bal_track - base_bal_track),
            "estimated_health_score_delta": est_score_delta,
        },
        "projections": projections,
        "disclaimer": "HYPOTHETICAL SIMULATION ONLY. This scenario does not modify your actual transactions, subscriptions, or bank balance.",
    }
