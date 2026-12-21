from datetime import date, timedelta
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.finance import Budget, SavingsGoal, Transaction
from app.models.intelligence import Notification
from app.models.recurring import Subscription
from app.models.user import UserPreference, UserProfile
from app.utils.money import format_inr, to_decimal


def create_notification(
    db: Session,
    user_id: UUID,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "info",
    dedup_key: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> Optional[Notification]:
    if dedup_key:
        exists = (
            db.query(Notification)
            .filter(Notification.user_id == user_id, Notification.dedup_key == dedup_key)
            .first()
        )
        if exists:
            return None
    notif = Notification(
        user_id=user_id,
        notification_type=notification_type,
        severity=severity,
        title=title,
        message=message,
        dedup_key=dedup_key,
        metadata_json=metadata,
    )
    db.add(notif)
    return notif


def evaluate_user_alerts(db: Session, user_id: UUID) -> int:
    """Evaluate budgets, upcoming subscriptions, low balance, and goals to create in-app alerts."""
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    today = date.today()
    created = 0

    # 1. Budget alerts
    if not prefs or prefs.budget_alerts:
        budgets = (
            db.query(Budget)
            .filter(Budget.user_id == user_id, Budget.month == today.month, Budget.year == today.year)
            .all()
        )
        month_start = date(today.year, today.month, 1)
        for b in budgets:
            spent = (
                db.query(func.coalesce(func.sum(Transaction.amount), 0))
                .filter(
                    Transaction.user_id == user_id,
                    Transaction.category_id == b.category_id,
                    Transaction.transaction_type == "expense",
                    Transaction.transaction_date >= month_start,
                    Transaction.transaction_date <= today,
                )
                .scalar()
            )
            spent_d = to_decimal(spent)
            pct = (spent_d / b.amount * Decimal("100")) if b.amount > 0 else Decimal("0")
            cat_name = b.category.name if b.category else "Category"

            if pct >= Decimal("100"):
                n = create_notification(
                    db, user_id, "budget_exceeded",
                    f"{cat_name} budget exceeded",
                    f"You have spent {format_inr(spent_d)} of your {format_inr(b.amount)} {cat_name} budget ({pct:.0f}%).",
                    severity="critical",
                    dedup_key=f"budget_100_{b.id}_{today.year}_{today.month}",
                )
                created += 1 if n else 0
            elif pct >= Decimal(b.alert_threshold_critical):
                n = create_notification(
                    db, user_id, "budget_warning",
                    f"{cat_name} budget at {pct:.0f}%",
                    f"You have used {format_inr(spent_d)} out of {format_inr(b.amount)} for {cat_name}.",
                    severity="warning",
                    dedup_key=f"budget_crit_{b.id}_{today.year}_{today.month}",
                )
                created += 1 if n else 0
            elif pct >= Decimal(b.alert_threshold_warning):
                n = create_notification(
                    db, user_id, "budget_warning",
                    f"{cat_name} budget reached {pct:.0f}%",
                    f"Heads up: {cat_name} spending is now {format_inr(spent_d)} of {format_inr(b.amount)}.",
                    severity="info",
                    dedup_key=f"budget_warn_{b.id}_{today.year}_{today.month}",
                )
                created += 1 if n else 0

    # 2. Upcoming subscriptions within 5 days
    if not prefs or prefs.subscription_reminders:
        soon = today + timedelta(days=5)
        subs = (
            db.query(Subscription)
            .filter(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                Subscription.next_due_date >= today,
                Subscription.next_due_date <= soon,
            )
            .all()
        )
        for s in subs:
            days_left = (s.next_due_date - today).days
            when_str = "today" if days_left == 0 else f"in {days_left} day{'s' if days_left > 1 else ''}"
            ntype = "upcoming_emi" if s.category and "emi" in s.category.name.lower() else "upcoming_subscription"
            n = create_notification(
                db, user_id, ntype,
                f"Upcoming: {s.name}",
                f"{s.name} ({format_inr(s.amount)}) is due {when_str} on {s.next_due_date.isoformat()}.",
                severity="warning" if days_left <= 1 else "info",
                dedup_key=f"sub_due_{s.id}_{s.next_due_date.isoformat()}",
            )
            created += 1 if n else 0

    # 3. Low balance warning
    if profile and (not prefs or prefs.low_balance_alerts):
        threshold = to_decimal(prefs.low_balance_threshold) if prefs else Decimal("2000.00")
        bal = to_decimal(profile.current_balance)
        if bal < threshold and threshold > 0:
            n = create_notification(
                db, user_id, "low_balance_warning",
                "Low balance alert",
                f"Your recorded balance ({format_inr(bal)}) is below your alert threshold of {format_inr(threshold)}.",
                severity="warning",
                dedup_key=f"low_bal_{today.isoformat()}",
            )
            created += 1 if n else 0

    # 4. Savings goal milestones
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id).all()
    for g in goals:
        pct = (g.current_amount / g.target_amount * Decimal("100")) if g.target_amount > 0 else Decimal("0")
        if pct >= Decimal("100"):
            n = create_notification(
                db, user_id, "savings_goal_progress",
                f"Goal achieved: {g.name}",
                f"Congratulations! You reached {format_inr(g.current_amount)} for {g.name}.",
                severity="success",
                dedup_key=f"goal_100_{g.id}",
            )
            created += 1 if n else 0
        elif pct >= Decimal("75"):
            n = create_notification(
                db, user_id, "savings_goal_progress",
                f"Almost there: {g.name}",
                f"You have saved {pct:.0f}% ({format_inr(g.current_amount)} of {format_inr(g.target_amount)}) toward {g.name}.",
                severity="success",
                dedup_key=f"goal_75_{g.id}",
            )
            created += 1 if n else 0

    if created > 0:
        db.commit()
    return created
