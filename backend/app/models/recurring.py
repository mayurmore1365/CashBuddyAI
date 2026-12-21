import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.finance import TransactionCategory


class Subscription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "subscriptions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("transaction_categories.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    merchant: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    frequency: Mapped[str] = mapped_column(String(24), default="monthly", nullable=False)  # weekly | monthly | quarterly | yearly
    next_due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[Optional[str]] = mapped_column(String(48), default="UPI AutoPay", nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)  # active | paused | cancelled
    is_essential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_auto_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    category: Mapped[Optional["TransactionCategory"]] = relationship()

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_subscription_amount_positive"),
        CheckConstraint("frequency IN ('weekly', 'monthly', 'quarterly', 'yearly')", name="ck_subscription_frequency"),
        CheckConstraint("status IN ('active', 'paused', 'cancelled')", name="ck_subscription_status"),
    )


class ScheduledPayment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "scheduled_payments"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("transaction_categories.id", ondelete="SET NULL"), nullable=True
    )
    matched_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False)  # scheduled | confirmed | skipped | cancelled
    is_essential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    subscription: Mapped[Optional["Subscription"]] = relationship()
    category: Mapped[Optional["TransactionCategory"]] = relationship()

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_scheduled_amount_positive"),
        CheckConstraint("status IN ('scheduled', 'confirmed', 'skipped', 'cancelled')", name="ck_scheduled_status"),
    )
