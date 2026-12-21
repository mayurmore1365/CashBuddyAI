from datetime import date
from decimal import Decimal
import math
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.ml.categorization_engine import HybridCategorizer, learn_from_override
from app.models.finance import CategorizationRule, FinancialAccount, Transaction, TransactionCategory
from app.models.user import User, UserProfile
from app.schemas.finance import (
    CategorizationRuleCreate,
    CategorizationRuleOut,
    CategoryCreate,
    CategoryOut,
    PaginatedTransactions,
    TransactionCreate,
    TransactionOut,
    TransactionUpdate,
)
from app.services.category_service import get_accessible_category, get_user_categories
from app.services.notification_service import evaluate_user_alerts
from app.services.recurring_service import try_match_transaction_to_scheduled
from app.utils.money import build_dedup_fingerprint, to_decimal

router = APIRouter(tags=["Transactions & Categories"])


def _adjust_balance(db: Session, user_id: UUID, tx_type: str, amount: Decimal, account_id: Optional[UUID] = None, reverse: bool = False) -> None:
    delta = to_decimal(amount) if tx_type == "income" else -to_decimal(amount)
    if reverse:
        delta = -delta
    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if profile:
        profile.current_balance = to_decimal(profile.current_balance) + delta
    if account_id:
        acct = db.query(FinancialAccount).filter(FinancialAccount.id == account_id, FinancialAccount.user_id == user_id).first()
        if acct:
            acct.current_balance = to_decimal(acct.current_balance) + delta


@router.get("/categories", response_model=List[CategoryOut])
def list_categories(
    type: Optional[str] = Query(default=None, pattern=r"^(income|expense)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_user_categories(db, current_user.id, tx_type=type)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(TransactionCategory)
        .filter(
            or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == current_user.id),
            TransactionCategory.name.ilike(payload.name.strip()),
            TransactionCategory.type == payload.type,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Category already exists.")
    cat = TransactionCategory(
        user_id=current_user.id,
        name=payload.name.strip(),
        type=payload.type,
        icon=payload.icon,
        color=payload.color,
        is_default=False,
        is_essential=payload.is_essential,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.get("/categorization/rules", response_model=List[CategorizationRuleOut])
def list_rules(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(CategorizationRule)
        .filter(CategorizationRule.user_id == current_user.id)
        .order_by(CategorizationRule.priority.asc(), CategorizationRule.times_applied.desc())
        .all()
    )


@router.post("/categorization/rules", response_model=CategorizationRuleOut, status_code=201)
def create_rule(
    payload: CategorizationRuleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = get_accessible_category(db, current_user.id, payload.category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    rule = CategorizationRule(
        user_id=current_user.id,
        category_id=cat.id,
        keyword=payload.keyword.strip().lower(),
        match_field=payload.match_field,
        transaction_type=payload.transaction_type or cat.type,
        priority=payload.priority,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/categorization/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rule = db.query(CategorizationRule).filter(CategorizationRule.id == rule_id, CategorizationRule.user_id == current_user.id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found.")
    db.delete(rule)
    db.commit()


@router.get("/categorization/status")
def get_ml_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cat = HybridCategorizer(db, current_user.id)
    return {
        "ml_models": cat.ml_status,
        "rules_count": len(cat.rules),
        "note": "ML categorization trains automatically with TF-IDF + Logistic Regression once you have at least 15 labeled transactions across 2+ categories.",
    }


@router.get("/transactions", response_model=PaginatedTransactions)
def list_transactions(
    search: Optional[str] = Query(default=None, max_length=120),
    category_id: Optional[UUID] = None,
    transaction_type: Optional[str] = Query(default=None, pattern=r"^(income|expense)$"),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    needs_review: Optional[bool] = None,
    sort_by: str = Query(default="transaction_date", pattern=r"^(transaction_date|amount|created_at)$"),
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction).filter(Transaction.user_id == current_user.id)

    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Transaction.title.ilike(pattern),
                Transaction.merchant.ilike(pattern),
                Transaction.description.ilike(pattern),
                Transaction.notes.ilike(pattern),
            )
        )
    if category_id:
        query = query.filter(Transaction.category_id == category_id)
    if transaction_type:
        query = query.filter(Transaction.transaction_type == transaction_type)
    if date_from:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to:
        query = query.filter(Transaction.transaction_date <= date_to)
    if needs_review is not None:
        query = query.filter(Transaction.needs_review.is_(needs_review))

    total = query.count()
    sort_col = getattr(Transaction, sort_by)
    order_fn = desc if sort_order == "desc" else asc
    items = (
        query.order_by(order_fn(sort_col), desc(Transaction.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedTransactions(
        items=[TransactionOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)) if total > 0 else 1,
    )


@router.post("/transactions", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    category_id = payload.category_id
    cat_source = "manual"
    cat_conf = Decimal("1.0000")
    needs_review = False

    if category_id:
        cat = get_accessible_category(db, current_user.id, category_id)
        if not cat:
            raise HTTPException(status_code=404, detail="Selected category not found.")
    else:
        engine = HybridCategorizer(db, current_user.id)
        res = engine.categorize(
            title=payload.title,
            description=payload.description or "",
            merchant=payload.merchant,
            tx_type=payload.transaction_type,
        )
        category_id = res.category_id
        cat_source = res.source
        cat_conf = res.confidence
        needs_review = res.needs_review

    if payload.account_id:
        acct = db.query(FinancialAccount).filter(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id).first()
        if not acct:
            raise HTTPException(status_code=404, detail="Account not found.")

    amt = to_decimal(payload.amount)
    tx = Transaction(
        user_id=current_user.id,
        account_id=payload.account_id,
        category_id=category_id,
        title=payload.title.strip(),
        amount=amt,
        transaction_type=payload.transaction_type,
        transaction_date=payload.transaction_date,
        payment_method=payload.payment_method,
        merchant=payload.merchant.strip() if payload.merchant else None,
        description=payload.description,
        original_description=payload.description,
        notes=payload.notes,
        source="manual",
        categorization_source=cat_source,
        categorization_confidence=cat_conf,
        needs_review=needs_review,
        dedup_fingerprint=None,  # Manual entries allow identical repeats on same day (e.g. two metro rides)
    )
    db.add(tx)
    db.flush()

    _adjust_balance(db, current_user.id, tx.transaction_type, tx.amount, tx.account_id)
    try_match_transaction_to_scheduled(db, current_user.id, tx)

    if payload.create_rule_from_override and category_id:
        learn_from_override(db, current_user.id, category_id, payload.transaction_type, merchant=payload.merchant, title=payload.title)

    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(tx)
    return TransactionOut.model_validate(tx)


@router.get("/transactions/{tx_id}", response_model=TransactionOut)
def get_transaction(tx_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == current_user.id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return TransactionOut.model_validate(tx)


@router.put("/transactions/{tx_id}", response_model=TransactionOut)
def update_transaction(
    tx_id: UUID,
    payload: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == current_user.id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    # Reverse old balance effect before applying updated values
    _adjust_balance(db, current_user.id, tx.transaction_type, tx.amount, tx.account_id, reverse=True)

    category_changed = False
    if payload.category_id is not None:
        cat = get_accessible_category(db, current_user.id, payload.category_id)
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found.")
        if tx.category_id != cat.id:
            category_changed = True
            tx.category_id = cat.id
            tx.categorization_source = "user_override"
            tx.categorization_confidence = Decimal("1.0000")
            tx.needs_review = False

    if payload.title is not None:
        tx.title = payload.title.strip()
    if payload.amount is not None:
        tx.amount = to_decimal(payload.amount)
    if payload.transaction_type is not None:
        tx.transaction_type = payload.transaction_type
    if payload.account_id is not None:
        acct = db.query(FinancialAccount).filter(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id).first()
        if not acct:
            raise HTTPException(status_code=404, detail="Account not found.")
        tx.account_id = acct.id
    if payload.transaction_date is not None:
        tx.transaction_date = payload.transaction_date
    if payload.payment_method is not None:
        tx.payment_method = payload.payment_method
    if payload.merchant is not None:
        tx.merchant = payload.merchant.strip()
    if payload.description is not None:
        tx.description = payload.description
    if payload.notes is not None:
        tx.notes = payload.notes
    if payload.needs_review is not None:
        tx.needs_review = payload.needs_review

    if (category_changed or payload.create_rule_from_override) and tx.category_id and payload.create_rule_from_override:
        learn_from_override(db, current_user.id, tx.category_id, tx.transaction_type, merchant=tx.merchant, title=tx.title)

    _adjust_balance(db, current_user.id, tx.transaction_type, tx.amount, tx.account_id)
    db.commit()
    evaluate_user_alerts(db, current_user.id)
    db.refresh(tx)
    return TransactionOut.model_validate(tx)


@router.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(tx_id: UUID, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tx = db.query(Transaction).filter(Transaction.id == tx_id, Transaction.user_id == current_user.id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    _adjust_balance(db, current_user.id, tx.transaction_type, tx.amount, tx.account_id, reverse=True)
    db.delete(tx)
    db.commit()
