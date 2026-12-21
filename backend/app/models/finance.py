import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, GUID
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class FinancialAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "financial_accounts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), default="bank", nullable=False)  # bank | cash | card | wallet | aa_future
    institution: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_four: Mapped[Optional[str]] = mapped_column(String(4), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TransactionCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "transaction_categories"

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)  # income | expense
    icon: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_essential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "name", "type", name="uq_category_user_name_type"),
        CheckConstraint("type IN ('income', 'expense')", name="ck_category_type"),
    )


class Transaction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "transactions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("financial_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("transaction_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    import_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("statement_import_batches.id", ondelete="SET NULL"), nullable=True, index=True
    )

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(16), nullable=False)  # income | expense
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[Optional[str]] = mapped_column(String(48), default="UPI", nullable=True)
    merchant: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    original_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual | import_csv | import_xlsx | import_pdf
    categorization_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # manual | rule | keyword | ml | user_override
    categorization_confidence: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dedup_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    matched_scheduled_payment_id: Mapped[Optional[uuid.UUID]] = mapped_column(GUID(), nullable=True)

    category: Mapped[Optional["TransactionCategory"]] = relationship()

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
        CheckConstraint("transaction_type IN ('income', 'expense')", name="ck_transaction_type"),
        Index("ix_transactions_user_date", "user_id", "transaction_date"),
        Index("ix_transactions_user_type_date", "user_id", "transaction_type", "transaction_date"),
        UniqueConstraint("user_id", "dedup_fingerprint", name="uq_transactions_user_dedup"),
    )


class CategorizationRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "categorization_rules"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("transaction_categories.id", ondelete="CASCADE"), nullable=False
    )
    keyword: Mapped[str] = mapped_column(String(120), nullable=False)
    match_field: Mapped[str] = mapped_column(String(32), default="any", nullable=False)  # any | merchant | description | title
    transaction_type: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    times_applied: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped["TransactionCategory"] = relationship()

    __table_args__ = (
        UniqueConstraint("user_id", "keyword", "category_id", name="uq_rule_user_keyword_cat"),
    )


class Budget(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "budgets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("transaction_categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    alert_threshold_warning: Mapped[int] = mapped_column(Integer, default=70, nullable=False)
    alert_threshold_critical: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    is_essential: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    category: Mapped["TransactionCategory"] = relationship()

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_budget_amount_positive"),
        CheckConstraint("month >= 1 AND month <= 12", name="ck_budget_month"),
        UniqueConstraint("user_id", "category_id", "month", "year", name="uq_budget_user_cat_period"),
    )


class SavingsGoal(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "savings_goals"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    current_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    target_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)  # low | medium | high
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("target_amount > 0", name="ck_goal_target_positive"),
        CheckConstraint("current_amount >= 0", name="ck_goal_current_nonnegative"),
    )
