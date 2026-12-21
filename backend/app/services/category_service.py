from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.finance import TransactionCategory
from app.utils.defaults import DEFAULT_CATEGORIES


def ensure_default_categories(db: Session) -> None:
    """Idempotently seed global default income and expense categories."""
    existing = {
        (c.name.lower(), c.type)
        for c in db.query(TransactionCategory)
        .filter(TransactionCategory.user_id.is_(None))
        .all()
    }
    added = False
    for item in DEFAULT_CATEGORIES:
        key = (item["name"].lower(), item["type"])
        if key not in existing:
            db.add(
                TransactionCategory(
                    user_id=None,
                    name=item["name"],
                    type=item["type"],
                    icon=item["icon"],
                    color=item["color"],
                    is_default=True,
                    is_essential=item["is_essential"],
                )
            )
            added = True
    if added:
        db.commit()


def get_user_categories(db: Session, user_id: UUID, tx_type: Optional[str] = None) -> List[TransactionCategory]:
    query = db.query(TransactionCategory).filter(
        or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == user_id)
    )
    if tx_type:
        query = query.filter(TransactionCategory.type == tx_type)
    return query.order_by(TransactionCategory.type, TransactionCategory.is_default.desc(), TransactionCategory.name).all()


def get_category_by_name_map(db: Session, user_id: UUID, tx_type: Optional[str] = None) -> Dict[str, TransactionCategory]:
    cats = get_user_categories(db, user_id, tx_type=tx_type)
    # User custom categories override default names if duplicated
    mapping: Dict[str, TransactionCategory] = {}
    for c in cats:
        mapping[c.name.lower()] = c
    return mapping


def get_accessible_category(db: Session, user_id: UUID, category_id: UUID) -> Optional[TransactionCategory]:
    return (
        db.query(TransactionCategory)
        .filter(
            TransactionCategory.id == category_id,
            or_(TransactionCategory.user_id.is_(None), TransactionCategory.user_id == user_id),
        )
        .first()
    )
