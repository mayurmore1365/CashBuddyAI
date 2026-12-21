import calendar
from datetime import date, timedelta
from decimal import Decimal
import math
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.transactions import _adjust_balance
from app.core.database import get_db
from app.core.security import utcnow
from app.models.finance import Budget, SavingsGoal, Transaction
from app.models.recurring import ScheduledPayment, Subscription
from app.models.user import User, UserProfile
from app.schemas.finance import (
    BudgetCreate,
    BudgetOut,
    BudgetUpdate,
    SavingsGoalCreate,
    SavingsGoalOut,
    SavingsGoalUpdate,
)
from app.schemas.recurring import (
    ScheduledPaymentAction,
    ScheduledPaymentOut,
    SubscriptionCreate,
    SubscriptionOut,
    SubscriptionUpdate,
)
from app.services.category_service import get_accessible_category
from app.services.notification_service import evaluate_user_alerts
from app.services.recurring_service import (
    advance_due_date,
    annual_equivalent,
    detect_recurring_candidates,
    monthly_equivalent,
    sync_scheduled_payments,
)
from app.utils.money import to_decimal

router = APIRouter(tags=["Budgets, Savings Goals & Subscriptions"])


# --- BUDGETS ---
def _serialize_budget(db: Session, user_id: UUID, b: Budget) -> BudgetOut:
    last_day = calendar.monthrange(b.year, b.month)[1]
    m_start, m_end = date(b.year, b.month, 1), date(b.year, b.month, last_day)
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
    amt = to_decimal(b.amount)
    remaining = amt - spent
    util = to_decimal((spent / amt * Decimal("100")) if amt > 0 else Decimal("0"))
    if util >= Decimal("100"):
        b_status = "exceeded"
    elif util >= Decimal(b.alert_threshold_critical):
        b_status = "critical"
    elif util >= Decimal(b.alert_threshold_warning):
        b_status = "warning"
    else:
        b_status = "on_track"

    return BudgetOut(
        id=b.id,
        category_id=b.category_id,
        category=b.category,
        month=b.month,
        year=b.year,
        amount=amt,
        spent=spent,
        remaining=remaining,
        utilization_pct=util,
        status=b_status,
        alert_threshold_warning=b.alert_threshold_warning,
        alert_threshold_critical=b.alert_threshold_critical,
        is_essential=b.is_essential,
    )


@router.get("/budgets", response_model=List[BudgetOut])
def list_budgets(
    month: Optional[int] = Query(default=None, ge=1, le=12),
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    m = month or today.month
    y = year or today.year
    rows = db.query(Budget).filter(Budget.user_id == current_user.id, Budget.month == m, Budget.year == y).all()
    return [_serialize_budget(db, current_user.id, b) for b in rows]


@router.post("/budgets", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
def create_budget(payload: BudgetCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cat = get_accessible_category(db, current_user.id, payload.category_id)
    if not cat or cat.type != "expense":
        raise HTTPException(status_code=400, detail="Please select a valid expense category.")
    if payload.alert_threshold_warning >= payload.alert_threshold_critical:
        raise HTTPException(status_code=400, detail="Warning threshold must be lower than critical threshold.")

    existing = (
        db.query(Budget)
        .filter(
            Budget.user_id == current_user.id,
            Budget.category_id == cat.id,
            Budget.month == payload.month,
            Budget.year == payload.year,
        )
        .first()
    )
    if existing:
        existing.amount = to_decimal(payload.amount)
        existing.alert_threshold_warning = payload.alert_threshold_warning
        existing.alert_threshold_critical = payload.alert_threshold_critical
        existing.is_essential = payload.is_essential
        b = existing
    else:
        b = Budget(
            user_id=current_user.id,
            category_id=cat.id,
            month=payload.month,
            year=payload.year,
            amount=to_decimal(payload.amount),
            alert_threshold_warning=payload.alert_threshold_warning,
            alert_threshold_critical=payload.alert_threshold_critical,
            is_essential=payload.is_essential,
        )
        db.add(b)
    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(b)
    return _serialize_budget(db, current_user.id, b)


@router.put("/budgets/{budget_id}", response_model=BudgetOut)
def update_budget(budget_id: UUID, payload: BudgetUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Budget not found.")
    if payload.amount is not None:
        b.amount = to_decimal(payload.amount)
    if payload.alert_threshold_warning is not None:
        b.alert_threshold_warning = payload.alert_threshold_warning
    if payload.alert_threshold_critical is not None:
        b.alert_threshold_critical = payload.alert_threshold_critical
    if payload.is_essential is not None:
        b.is_essential = payload.is_essential
    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(b)
    return _serialize_budget(db, current_user.id, b)


@router.delete("/budgets/{budget_id}", status_code=204)
def delete_budget(budget_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.query(Budget).filter(Budget.id == budget_id, Budget.user_id == current_user.id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Budget not found.")
    db.delete(b)
    db.commit()


# --- SAVINGS GOALS ---
def _serialize_goal(g: SavingsGoal, monthly_capacity: Decimal) -> SavingsGoalOut:
    target = to_decimal(g.target_amount)
    current = to_decimal(g.current_amount)
    remaining = max(Decimal("0.00"), target - current)
    pct = min(Decimal("100.00"), to_decimal((current / target * Decimal("100")) if target > 0 else Decimal("0")))
    req_monthly = None
    est_date = None
    today = date.today()
    if remaining > 0 and g.target_date and g.target_date > today:
        months_left = max(1, math.ceil((g.target_date - today).days / 30))
        req_monthly = to_decimal(remaining / Decimal(months_left))
    if remaining > 0 and monthly_capacity > 0:
        months_needed = math.ceil(float(remaining / monthly_capacity))
        est_date = today + timedelta(days=min(months_needed * 30, 3650))
    elif remaining == 0:
        est_date = today

    return SavingsGoalOut(
        id=g.id,
        name=g.name,
        target_amount=target,
        current_amount=current,
        remaining_amount=remaining,
        completion_pct=pct,
        required_monthly_savings=req_monthly,
        estimated_completion_date=est_date,
        target_date=g.target_date,
        priority=g.priority,
        description=g.description,
        is_completed=remaining == 0,
    )


@router.get("/goals", response_model=List[SavingsGoalOut])
def list_goals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    cap = to_decimal(profile.monthly_savings_target) if profile else Decimal("0.00")
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).order_by(SavingsGoal.created_at.desc()).all()
    return [_serialize_goal(g, cap) for g in goals]


@router.post("/goals", response_model=SavingsGoalOut, status_code=201)
def create_goal(payload: SavingsGoalCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = to_decimal(payload.target_amount)
    curr = to_decimal(payload.current_amount)
    g = SavingsGoal(
        user_id=current_user.id,
        name=payload.name.strip(),
        target_amount=target,
        current_amount=curr,
        target_date=payload.target_date,
        priority=payload.priority,
        description=payload.description,
        is_completed=curr >= target,
        completed_at=utcnow() if curr >= target else None,
    )
    db.add(g)
    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(g)
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    return _serialize_goal(g, to_decimal(profile.monthly_savings_target) if profile else Decimal("0"))


@router.put("/goals/{goal_id}", response_model=SavingsGoalOut)
def update_goal(goal_id: UUID, payload: SavingsGoalUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    if payload.name is not None:
        g.name = payload.name.strip()
    if payload.target_amount is not None:
        g.target_amount = to_decimal(payload.target_amount)
    if payload.current_amount is not None:
        g.current_amount = max(Decimal("0.00"), to_decimal(payload.current_amount))
    elif payload.add_contribution is not None:
        g.current_amount = max(Decimal("0.00"), to_decimal(g.current_amount) + to_decimal(payload.add_contribution))
    if payload.target_date is not None:
        g.target_date = payload.target_date
    if payload.priority is not None:
        g.priority = payload.priority
    if payload.description is not None:
        g.description = payload.description
    g.is_completed = to_decimal(g.current_amount) >= to_decimal(g.target_amount)
    if g.is_completed and not g.completed_at:
        g.completed_at = utcnow()
    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(g)
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    return _serialize_goal(g, to_decimal(profile.monthly_savings_target) if profile else Decimal("0"))


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = db.query(SavingsGoal).filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Savings goal not found.")
    db.delete(g)
    db.commit()


# --- SUBSCRIPTIONS & SCHEDULED PAYMENTS ---
def _serialize_sub(s: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        id=s.id,
        name=s.name,
        merchant=s.merchant,
        amount=to_decimal(s.amount),
        frequency=s.frequency,
        next_due_date=s.next_due_date,
        monthly_equivalent=monthly_equivalent(s.amount, s.frequency),
        annual_equivalent=annual_equivalent(s.amount, s.frequency),
        category_id=s.category_id,
        category=s.category,
        payment_method=s.payment_method,
        status=s.status,
        is_essential=s.is_essential,
        is_auto_detected=s.is_auto_detected,
        notes=s.notes,
    )


@router.get("/subscriptions")
def list_subscriptions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sync_scheduled_payments(db, current_user.id)
    subs = db.query(Subscription).filter(Subscription.user_id == current_user.id).order_by(Subscription.next_due_date.asc()).all()
    items = [_serialize_sub(s) for s in subs]
    active = [i for i in items if i.status == "active"]
    monthly_total = sum((i.monthly_equivalent for i in active), Decimal("0.00"))
    annual_total = sum((i.annual_equivalent for i in active), Decimal("0.00"))
    return {
        "items": [i.model_dump(mode="json") for i in items],
        "summary": {
            "active_count": len(active),
            "cancelled_count": sum(1 for i in items if i.status == "cancelled"),
            "monthly_cost": float(to_decimal(monthly_total)),
            "annual_cost": float(to_decimal(annual_total)),
        },
    }


@router.post("/subscriptions", response_model=SubscriptionOut, status_code=201)
def create_subscription(payload: SubscriptionCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.category_id and not get_accessible_category(db, current_user.id, payload.category_id):
        raise HTTPException(status_code=404, detail="Category not found.")
    s = Subscription(
        user_id=current_user.id,
        category_id=payload.category_id,
        name=payload.name.strip(),
        merchant=payload.merchant.strip() if payload.merchant else payload.name.strip(),
        amount=to_decimal(payload.amount),
        frequency=payload.frequency,
        next_due_date=payload.next_due_date,
        payment_method=payload.payment_method,
        status=payload.status,
        is_essential=payload.is_essential,
        notes=payload.notes,
    )
    db.add(s)
    db.commit()
    sync_scheduled_payments(db, current_user.id)
    db.refresh(s)
    return _serialize_sub(s)


@router.put("/subscriptions/{sub_id}", response_model=SubscriptionOut)
def update_subscription(sub_id: UUID, payload: SubscriptionUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(Subscription).filter(Subscription.id == sub_id, Subscription.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Subscription not found.")
    for field in ("name", "merchant", "frequency", "next_due_date", "category_id", "payment_method", "status", "is_essential", "notes"):
        val = getattr(payload, field)
        if val is not None:
            setattr(s, field, val)
    if payload.amount is not None:
        s.amount = to_decimal(payload.amount)
    db.commit()
    db.refresh(s)
    return _serialize_sub(s)


@router.delete("/subscriptions/{sub_id}", status_code=204)
def delete_subscription(sub_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(Subscription).filter(Subscription.id == sub_id, Subscription.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Subscription not found.")
    db.delete(s)
    db.commit()


@router.get("/subscriptions/detect")
def detect_subscriptions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"candidates": detect_recurring_candidates(db, current_user.id)}


@router.get("/scheduled-payments", response_model=List[ScheduledPaymentOut])
def list_scheduled_payments(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sync_scheduled_payments(db, current_user.id)
    return (
        db.query(ScheduledPayment)
        .filter(ScheduledPayment.user_id == current_user.id)
        .order_by(ScheduledPayment.due_date.asc())
        .limit(60)
        .all()
    )


@router.post("/scheduled-payments/{sp_id}/action")
def act_on_scheduled_payment(
    sp_id: UUID,
    payload: ScheduledPaymentAction,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sp = db.query(ScheduledPayment).filter(ScheduledPayment.id == sp_id, ScheduledPayment.user_id == current_user.id).first()
    if not sp:
        raise HTTPException(status_code=404, detail="Scheduled payment not found.")

    if payload.amount is not None:
        sp.amount = to_decimal(payload.amount)
    if payload.due_date is not None:
        sp.due_date = payload.due_date

    if payload.action == "confirm":
        if sp.status == "confirmed":
            raise HTTPException(status_code=400, detail="Payment already confirmed.")
        sp.status = "confirmed"
        sp.confirmed_at = utcnow()
        if payload.record_transaction and not sp.matched_transaction_id:
            tx = Transaction(
                user_id=current_user.id,
                category_id=sp.category_id,
                title=sp.title,
                amount=to_decimal(sp.amount),
                transaction_type="expense",
                transaction_date=sp.due_date,
                payment_method="AutoPay",
                merchant=sp.title,
                description=f"Confirmed scheduled payment: {sp.title}",
                source="manual",
                categorization_source="manual",
                categorization_confidence=Decimal("1.0000"),
                matched_scheduled_payment_id=sp.id,
            )
            db.add(tx)
            db.flush()
            sp.matched_transaction_id = tx.id
            _adjust_balance(db, current_user.id, "expense", tx.amount)
        if sp.subscription_id:
            sub = db.query(Subscription).filter(Subscription.id == sp.subscription_id).first()
            if sub:
                sub.next_due_date = advance_due_date(sp.due_date, sub.frequency)
    elif payload.action == "skip":
        sp.status = "skipped"
        if sp.subscription_id:
            sub = db.query(Subscription).filter(Subscription.id == sp.subscription_id).first()
            if sub and sub.next_due_date <= sp.due_date:
                sub.next_due_date = advance_due_date(sp.due_date, sub.frequency)
    elif payload.action == "cancel":
        sp.status = "cancelled"

    db.commit()
    return {"message": f"Scheduled payment {payload.action}ed successfully.", "status": sp.status}
