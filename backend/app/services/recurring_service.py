"""Recurring payments, subscriptions, and scheduled payment management.

Clearly separates scheduled payments from confirmed actual transactions
and matches imported transactions to scheduled payments to avoid double counting.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re
from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models.finance import Transaction
from app.models.recurring import ScheduledPayment, Subscription
from app.utils.money import to_decimal

FREQUENCY_MONTH_MULTIPLIER = {
    "weekly": Decimal("4.3333"),
    "monthly": Decimal("1"),
    "quarterly": Decimal("0.3333"),
    "yearly": Decimal("0.0833"),
}

FREQUENCY_DAYS = {
    "weekly": 7,
    "monthly": 30,
    "quarterly": 91,
    "yearly": 365,
}


def monthly_equivalent(amount: Decimal, frequency: str) -> Decimal:
    mult = FREQUENCY_MONTH_MULTIPLIER.get(frequency, Decimal("1"))
    return to_decimal(to_decimal(amount) * mult)


def annual_equivalent(amount: Decimal, frequency: str) -> Decimal:
    return to_decimal(monthly_equivalent(amount, frequency) * Decimal("12"))


def advance_due_date(current_due: date, frequency: str) -> date:
    if frequency == "weekly":
        return current_due + timedelta(days=7)
    if frequency == "quarterly":
        month = current_due.month + 3
        year = current_due.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        day = min(current_due.day, 28)
        return date(year, month, day)
    if frequency == "yearly":
        try:
            return date(current_due.year + 1, current_due.month, current_due.day)
        except ValueError:
            return date(current_due.year + 1, current_due.month, 28)
    # monthly default
    month = current_due.month + 1
    year = current_due.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    day = min(current_due.day, 28)
    return date(year, month, day)


def _normalize_merchant_key(tx: Transaction) -> str:
    raw = (tx.merchant or tx.title or "").lower().strip()
    raw = re.sub(r"\d+", "", raw)
    raw = re.sub(r"[^a-z\s]", " ", raw)
    tokens = [t for t in raw.split() if len(t) >= 2]
    return " ".join(tokens[:3])


def detect_recurring_candidates(db: Session, user_id: UUID) -> List[dict]:
    """Detect probable recurring payments from historical expense transactions."""
    cutoff = date.today() - timedelta(days=190)
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= cutoff,
        )
        .order_by(Transaction.transaction_date.asc())
        .all()
    )

    existing_subs = {
        (s.merchant or s.name).lower().strip()
        for s in db.query(Subscription).filter(Subscription.user_id == user_id).all()
    }

    groups: Dict[str, List[Transaction]] = defaultdict(list)
    for tx in txs:
        key = _normalize_merchant_key(tx)
        if len(key) >= 3:
            groups[key].append(tx)

    candidates = []
    for key, items in groups.items():
        if len(items) < 2:
            continue
        if any(key in ex or ex in key for ex in existing_subs if ex):
            continue
        amounts = [to_decimal(t.amount) for t in items]
        avg_amt = sum(amounts) / Decimal(len(amounts))
        if avg_amt <= 0:
            continue
        # Require similar amounts (within 15% of average)
        if any(abs(a - avg_amt) / avg_amt > Decimal("0.15") for a in amounts):
            continue

        # Check intervals
        dates = [t.transaction_date for t in items]
        intervals = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
        intervals = [d for d in intervals if d >= 4]
        if not intervals:
            continue
        avg_interval = sum(intervals) / len(intervals)

        freq = None
        if 5 <= avg_interval <= 9:
            freq = "weekly"
        elif 24 <= avg_interval <= 36:
            freq = "monthly"
        elif 80 <= avg_interval <= 105:
            freq = "quarterly"
        elif 340 <= avg_interval <= 390:
            freq = "yearly"

        if not freq:
            continue

        last_tx = items[-1]
        next_due = advance_due_date(last_tx.transaction_date, freq)
        candidates.append({
            "name": (last_tx.merchant or last_tx.title)[:80],
            "merchant": last_tx.merchant or last_tx.title,
            "amount": to_decimal(avg_amt),
            "frequency": freq,
            "occurrences": len(items),
            "last_paid_date": last_tx.transaction_date.isoformat(),
            "suggested_next_due_date": next_due.isoformat(),
            "category_id": str(last_tx.category_id) if last_tx.category_id else None,
            "category_name": last_tx.category.name if last_tx.category else None,
            "confidence": "high" if len(items) >= 3 else "medium",
        })
    return candidates


def sync_scheduled_payments(db: Session, user_id: UUID, horizon_days: int = 35) -> int:
    """Create upcoming scheduled payment records for active subscriptions without duplicating."""
    today = date.today()
    horizon = today + timedelta(days=horizon_days)
    subs = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            Subscription.next_due_date <= horizon,
        )
        .all()
    )
    created = 0
    for s in subs:
        due = s.next_due_date
        if due < today - timedelta(days=30):
            continue
        exists = (
            db.query(ScheduledPayment)
            .filter(
                ScheduledPayment.user_id == user_id,
                ScheduledPayment.subscription_id == s.id,
                ScheduledPayment.due_date == due,
            )
            .first()
        )
        if not exists:
            sp = ScheduledPayment(
                user_id=user_id,
                subscription_id=s.id,
                category_id=s.category_id,
                title=s.name,
                amount=s.amount,
                due_date=due,
                status="scheduled",
                is_essential=s.is_essential,
                notes=f"Auto-scheduled from {s.frequency} subscription",
            )
            db.add(sp)
            created += 1
    if created > 0:
        db.commit()
    return created


def try_match_transaction_to_scheduled(db: Session, user_id: UUID, tx: Transaction) -> Optional[ScheduledPayment]:
    """Attempt to match an actual expense transaction with an open scheduled payment."""
    if tx.transaction_type != "expense":
        return None
    window_start = tx.transaction_date - timedelta(days=7)
    window_end = tx.transaction_date + timedelta(days=7)
    candidates = (
        db.query(ScheduledPayment)
        .filter(
            ScheduledPayment.user_id == user_id,
            ScheduledPayment.status == "scheduled",
            ScheduledPayment.due_date >= window_start,
            ScheduledPayment.due_date <= window_end,
        )
        .all()
    )
    tx_text = f"{tx.title} {tx.merchant or ''} {tx.description or ''}".lower()
    for sp in candidates:
        amt_diff = abs(to_decimal(tx.amount) - to_decimal(sp.amount))
        tolerance = max(Decimal("5.00"), to_decimal(sp.amount) * Decimal("0.05"))
        if amt_diff <= tolerance:
            title_words = [w for w in sp.title.lower().split() if len(w) >= 3]
            if any(w in tx_text for w in title_words):
                sp.status = "confirmed"
                sp.matched_transaction_id = tx.id
                sp.confirmed_at = utcnow()
                tx.matched_scheduled_payment_id = sp.id
                if sp.subscription_id:
                    sub = db.query(Subscription).filter(Subscription.id == sp.subscription_id).first()
                    if sub and sub.next_due_date <= sp.due_date:
                        sub.next_due_date = advance_due_date(sp.due_date, sub.frequency)
                return sp
    return None
