from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SimulationRequest(BaseModel):
    scenario_type: str = Field(
        default="custom",
        pattern=r"^(reduce_category|monthly_savings|one_time_purchase|income_change|cancel_subscriptions|budget_change|custom)$",
    )
    label: Optional[str] = None
    category_name: Optional[str] = None
    monthly_expense_delta: Decimal = Decimal("0.00")  # negative = reduce spending, positive = increase
    monthly_income_delta: Decimal = Decimal("0.00")
    income_change_pct: Decimal = Decimal("0.00")
    one_time_expense: Decimal = Field(default=Decimal("0.00"), ge=0)
    extra_monthly_savings: Decimal = Field(default=Decimal("0.00"), ge=0)
    cancelled_subscription_ids: List[UUID] = Field(default_factory=list)
    horizon_months: int = Field(default=6, ge=1, le=36)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[UUID] = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    role: str
    content: str
    provider: Optional[str] = None
    grounded_facts_json: Optional[Dict[str, Any]] = None
    created_at: datetime


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    notification_type: str
    severity: str
    title: str
    message: str
    is_read: bool
    read_at: Optional[datetime] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime
