from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    type: str
    icon: Optional[str] = None
    color: Optional[str] = None
    is_default: bool
    is_essential: bool


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=64)
    type: str = Field(..., pattern=r"^(income|expense)$")
    icon: Optional[str] = Field(default="tag", max_length=48)
    color: Optional[str] = Field(default="#2563eb", max_length=16)
    is_essential: bool = False


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    account_type: str
    institution: Optional[str] = None
    last_four: Optional[str] = None
    currency: str
    opening_balance: Decimal
    current_balance: Decimal
    source: str
    is_default: bool
    is_active: bool


class AccountCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    account_type: str = Field(default="bank", pattern=r"^(bank|cash|card|wallet)$")
    institution: Optional[str] = Field(default=None, max_length=100)
    last_four: Optional[str] = Field(default=None, max_length=4)
    opening_balance: Decimal = Field(default=Decimal("0.00"))


class TransactionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    transaction_type: str = Field(..., pattern=r"^(income|expense)$")
    category_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    transaction_date: date
    payment_method: Optional[str] = Field(default="UPI", max_length=48)
    merchant: Optional[str] = Field(default=None, max_length=140)
    description: Optional[str] = None
    notes: Optional[str] = None
    create_rule_from_override: bool = False


class TransactionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    transaction_type: Optional[str] = Field(default=None, pattern=r"^(income|expense)$")
    category_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    transaction_date: Optional[date] = None
    payment_method: Optional[str] = Field(default=None, max_length=48)
    merchant: Optional[str] = Field(default=None, max_length=140)
    description: Optional[str] = None
    notes: Optional[str] = None
    needs_review: Optional[bool] = None
    create_rule_from_override: bool = False


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: Optional[UUID] = None
    category_id: Optional[UUID] = None
    category: Optional[CategoryOut] = None
    title: str
    amount: Decimal
    transaction_type: str
    transaction_date: date
    payment_method: Optional[str] = None
    merchant: Optional[str] = None
    description: Optional[str] = None
    original_description: Optional[str] = None
    notes: Optional[str] = None
    source: str
    categorization_source: Optional[str] = None
    categorization_confidence: Optional[Decimal] = None
    needs_review: bool
    matched_scheduled_payment_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


class PaginatedTransactions(BaseModel):
    items: List[TransactionOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class CategorizationRuleCreate(BaseModel):
    category_id: UUID
    keyword: str = Field(..., min_length=2, max_length=120)
    match_field: str = Field(default="any", pattern=r"^(any|merchant|description|title)$")
    transaction_type: Optional[str] = Field(default=None, pattern=r"^(income|expense)$")
    priority: int = Field(default=100, ge=1, le=1000)


class CategorizationRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category_id: UUID
    category: Optional[CategoryOut] = None
    keyword: str
    match_field: str
    transaction_type: Optional[str] = None
    priority: int
    times_applied: int
    is_active: bool


class BudgetCreate(BaseModel):
    category_id: UUID
    month: int = Field(..., ge=1, le=12)
    year: int = Field(..., ge=2020, le=2100)
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    alert_threshold_warning: int = Field(default=70, ge=10, le=99)
    alert_threshold_critical: int = Field(default=90, ge=20, le=100)
    is_essential: bool = False


class BudgetUpdate(BaseModel):
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    alert_threshold_warning: Optional[int] = Field(default=None, ge=10, le=99)
    alert_threshold_critical: Optional[int] = Field(default=None, ge=20, le=100)
    is_essential: Optional[bool] = None


class BudgetOut(BaseModel):
    id: UUID
    category_id: UUID
    category: CategoryOut
    month: int
    year: int
    amount: Decimal
    spent: Decimal
    remaining: Decimal
    utilization_pct: Decimal
    status: str  # on_track | warning | critical | exceeded
    alert_threshold_warning: int
    alert_threshold_critical: int
    is_essential: bool


class SavingsGoalCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    target_amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    current_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    target_date: Optional[date] = None
    priority: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    description: Optional[str] = None


class SavingsGoalUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    target_amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    current_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    add_contribution: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    target_date: Optional[date] = None
    priority: Optional[str] = Field(default=None, pattern=r"^(low|medium|high)$")
    description: Optional[str] = None


class SavingsGoalOut(BaseModel):
    id: UUID
    name: str
    target_amount: Decimal
    current_amount: Decimal
    remaining_amount: Decimal
    completion_pct: Decimal
    required_monthly_savings: Optional[Decimal] = None
    estimated_completion_date: Optional[date] = None
    target_date: Optional[date] = None
    priority: str
    description: Optional[str] = None
    is_completed: bool
    note: str = "Goal progress is tracked separately from bank transactions to avoid double counting."
