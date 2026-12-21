from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.finance import CategoryOut


class SubscriptionCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    merchant: Optional[str] = Field(default=None, max_length=120)
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    frequency: str = Field(default="monthly", pattern=r"^(weekly|monthly|quarterly|yearly)$")
    next_due_date: date
    category_id: Optional[UUID] = None
    payment_method: Optional[str] = Field(default="UPI AutoPay", max_length=48)
    status: str = Field(default="active", pattern=r"^(active|paused|cancelled)$")
    is_essential: bool = False
    notes: Optional[str] = None


class SubscriptionUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    merchant: Optional[str] = Field(default=None, max_length=120)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    frequency: Optional[str] = Field(default=None, pattern=r"^(weekly|monthly|quarterly|yearly)$")
    next_due_date: Optional[date] = None
    category_id: Optional[UUID] = None
    payment_method: Optional[str] = Field(default=None, max_length=48)
    status: Optional[str] = Field(default=None, pattern=r"^(active|paused|cancelled)$")
    is_essential: Optional[bool] = None
    notes: Optional[str] = None


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    merchant: Optional[str] = None
    amount: Decimal
    frequency: str
    next_due_date: date
    monthly_equivalent: Decimal = Decimal("0.00")
    annual_equivalent: Decimal = Decimal("0.00")
    category_id: Optional[UUID] = None
    category: Optional[CategoryOut] = None
    payment_method: Optional[str] = None
    status: str
    is_essential: bool
    is_auto_detected: bool
    notes: Optional[str] = None


class ScheduledPaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    subscription_id: Optional[UUID] = None
    category_id: Optional[UUID] = None
    category: Optional[CategoryOut] = None
    matched_transaction_id: Optional[UUID] = None
    title: str
    amount: Decimal
    due_date: date
    status: str
    is_essential: bool
    confirmed_at: Optional[datetime] = None
    notes: Optional[str] = None


class ScheduledPaymentAction(BaseModel):
    action: str = Field(..., pattern=r"^(confirm|skip|cancel)$")
    amount: Optional[Decimal] = Field(default=None, gt=0)
    due_date: Optional[date] = None
    record_transaction: bool = True
