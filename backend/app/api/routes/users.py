from datetime import date, timedelta
from decimal import Decimal
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import get_client_ip
from app.models.finance import (
    Budget,
    CategorizationRule,
    FinancialAccount,
    SavingsGoal,
    Transaction,
)
from app.models.imports import UploadedStatement
from app.models.recurring import Subscription
from app.models.user import AuditLog, User, UserPreference, UserProfile
from app.schemas.auth import (
    OnboardingRequest,
    PreferencesUpdateRequest,
    ProfileUpdateRequest,
    UserOut,
    UserPreferenceOut,
)
from app.schemas.finance import AccountCreate, AccountOut
from app.services.audit_service import log_event
from app.services.category_service import get_category_by_name_map
from app.utils.defaults import DEFAULT_ESSENTIAL_CATEGORIES, DEFAULT_HEALTH_SCORE_WEIGHTS
from app.utils.money import safe_float_for_chart, to_decimal

router = APIRouter(prefix="/users", tags=["Users, Onboarding & Privacy"])


def _get_or_create_profile(db: Session, user_id) -> UserProfile:
    prof = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if not prof:
        prof = UserProfile(user_id=user_id)
        db.add(prof)
        db.flush()
    return prof


def _get_or_create_prefs(db: Session, user_id) -> UserPreference:
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if not prefs:
        prefs = UserPreference(
            user_id=user_id,
            essential_categories=DEFAULT_ESSENTIAL_CATEGORIES,
            health_score_weights=DEFAULT_HEALTH_SCORE_WEIGHTS,
        )
        db.add(prefs)
        db.flush()
    return prefs


@router.post("/onboarding", response_model=UserOut)
def complete_onboarding(
    payload: OnboardingRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user.id)
    profile.current_balance = to_decimal(payload.current_balance)
    profile.monthly_income = to_decimal(payload.monthly_income)
    profile.income_source = payload.income_source
    profile.income_frequency = payload.income_frequency
    profile.expected_income_day = payload.expected_income_day
    profile.monthly_savings_target = to_decimal(payload.monthly_savings_target)
    profile.emergency_fund_target = to_decimal(payload.emergency_fund_target)
    profile.currency = payload.currency or "INR"
    profile.occupation = payload.occupation
    profile.commitments_json = {k: safe_float_for_chart(to_decimal(v)) for k, v in payload.commitments.items() if to_decimal(v) > 0}

    # Update default account balance
    acct = db.query(FinancialAccount).filter(FinancialAccount.user_id == current_user.id, FinancialAccount.is_default.is_(True)).first()
    if acct:
        acct.opening_balance = to_decimal(payload.current_balance)
        acct.current_balance = to_decimal(payload.current_balance)
    else:
        db.add(FinancialAccount(
            user_id=current_user.id,
            name="Primary Account",
            account_type="bank",
            currency=profile.currency,
            opening_balance=to_decimal(payload.current_balance),
            current_balance=to_decimal(payload.current_balance),
            is_default=True,
        ))

    # Optionally seed monthly subscriptions from recurring commitments (rent, internet, mobile, EMI, etc.)
    cat_map = get_category_by_name_map(db, current_user.id, tx_type="expense")
    existing_sub_names = {s.name.lower() for s in db.query(Subscription).filter(Subscription.user_id == current_user.id).all()}
    next_due = date.today() + timedelta(days=15)
    commitment_category_map = {
        "rent": "rent",
        "electricity": "utilities",
        "internet": "utilities",
        "mobile": "utilities",
        "education": "education",
        "emi": "emi and loans",
        "insurance": "emi and loans",
        "other": "other expenses",
    }
    for key, raw_amt in payload.commitments.items():
        amt = to_decimal(raw_amt)
        if amt <= 0:
            continue
        nice_name = key.replace("_", " ").title()
        if nice_name.lower() in existing_sub_names:
            continue
        mapped_cat_name = commitment_category_map.get(key.lower().split("_")[0], "utilities")
        cat = cat_map.get(mapped_cat_name)
        db.add(
            Subscription(
                user_id=current_user.id,
                category_id=cat.id if cat else None,
                name=nice_name,
                merchant=nice_name,
                amount=amt,
                frequency="monthly",
                next_due_date=next_due,
                status="active",
                is_essential=True,
                notes="Added during initial financial onboarding",
            )
        )

    current_user.onboarding_completed = True
    log_event(db, "user.onboarding_completed", user_id=current_user.id, ip_address=get_client_ip(request))
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.put("/profile", response_model=UserOut)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = _get_or_create_profile(db, current_user.id)
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    for field in (
        "phone_number", "avatar_url", "occupation", "currency",
        "income_source", "income_frequency", "expected_income_day",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)
    for dec_field in ("current_balance", "monthly_income", "monthly_savings_target", "emergency_fund_target"):
        val = getattr(payload, dec_field)
        if val is not None:
            setattr(profile, dec_field, to_decimal(val))
    if payload.commitments_json is not None:
        profile.commitments_json = {k: safe_float_for_chart(to_decimal(v)) for k, v in payload.commitments_json.items()}
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.get("/preferences", response_model=UserPreferenceOut)
def get_preferences(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prefs = _get_or_create_prefs(db, current_user.id)
    db.commit()
    return UserPreferenceOut.model_validate(prefs)


@router.put("/preferences", response_model=UserPreferenceOut)
def update_preferences(
    payload: PreferencesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = _get_or_create_prefs(db, current_user.id)
    for field in ("theme", "budget_alerts", "subscription_reminders", "low_balance_alerts", "ai_insights_enabled", "email_notifications", "essential_categories"):
        val = getattr(payload, field)
        if val is not None:
            setattr(prefs, field, val)
    if payload.low_balance_threshold is not None:
        prefs.low_balance_threshold = to_decimal(payload.low_balance_threshold)
    if payload.health_score_weights is not None:
        if sum(payload.health_score_weights.values()) != 100:
            raise HTTPException(status_code=400, detail="Health score weights must sum to exactly 100%.")
        prefs.health_score_weights = payload.health_score_weights
    db.commit()
    db.refresh(prefs)
    return UserPreferenceOut.model_validate(prefs)


@router.get("/accounts", response_model=List[AccountOut])
def list_accounts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(FinancialAccount)
        .filter(FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))
        .order_by(FinancialAccount.is_default.desc(), FinancialAccount.name)
        .all()
    )


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(
    payload: AccountCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acct = FinancialAccount(
        user_id=current_user.id,
        name=payload.name.strip(),
        account_type=payload.account_type,
        institution=payload.institution,
        last_four=payload.last_four,
        opening_balance=to_decimal(payload.opening_balance),
        current_balance=to_decimal(payload.opening_balance),
        source="manual",
    )
    db.add(acct)
    db.commit()
    db.refresh(acct)
    return acct


@router.get("/privacy/export")
def export_personal_data(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download complete user data archive in JSON format."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first()
    txs = db.query(Transaction).filter(Transaction.user_id == current_user.id).all()
    budgets = db.query(Budget).filter(Budget.user_id == current_user.id).all()
    goals = db.query(SavingsGoal).filter(SavingsGoal.user_id == current_user.id).all()
    subs = db.query(Subscription).filter(Subscription.user_id == current_user.id).all()
    rules = db.query(CategorizationRule).filter(CategorizationRule.user_id == current_user.id).all()

    bundle = {
        "exported_by": "CashBuddy AI",
        "user": {
            "id": str(current_user.id),
            "full_name": current_user.full_name,
            "email": current_user.email,
            "created_at": current_user.created_at.isoformat(),
        },
        "profile": {
            "currency": profile.currency if profile else "INR",
            "current_balance": str(profile.current_balance) if profile else "0.00",
            "monthly_income": str(profile.monthly_income) if profile else "0.00",
            "monthly_savings_target": str(profile.monthly_savings_target) if profile else "0.00",
        },
        "transactions": [
            {
                "date": t.transaction_date.isoformat(),
                "title": t.title,
                "amount": str(t.amount),
                "type": t.transaction_type,
                "category": t.category.name if t.category else None,
                "merchant": t.merchant,
                "payment_method": t.payment_method,
                "description": t.description,
                "source": t.source,
            }
            for t in txs
        ],
        "budgets": [{"month": b.month, "year": b.year, "amount": str(b.amount), "category": b.category.name if b.category else None} for b in budgets],
        "savings_goals": [{"name": g.name, "target": str(g.target_amount), "current": str(g.current_amount)} for g in goals],
        "subscriptions": [{"name": s.name, "amount": str(s.amount), "frequency": s.frequency, "status": s.status} for s in subs],
        "categorization_rules": [{"keyword": r.keyword, "category": r.category.name if r.category else None} for r in rules],
    }
    log_event(db, "privacy.export_data", user_id=current_user.id, ip_address=get_client_ip(request))
    db.commit()
    return Response(
        content=json.dumps(bundle, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="cashbuddy-personal-data.json"'},
    )


@router.get("/privacy/audit-logs")
def get_my_audit_logs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == current_user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": str(l.id),
            "action": l.action,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.delete("/privacy/account")
def delete_account(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permanently delete the authenticated user's account and stored statements."""
    statements = db.query(UploadedStatement).filter(UploadedStatement.user_id == current_user.id).all()
    from app.core.config import settings
    for st in statements:
        path = settings.upload_path / st.stored_filename
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
    log_event(db, "privacy.account_deleted", user_id=None, ip_address=get_client_ip(request))
    db.delete(current_user)
    db.commit()
    return {"message": "Your account and all associated financial data have been permanently deleted."}
