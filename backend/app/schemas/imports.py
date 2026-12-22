from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ColumnMapping(BaseModel):
    date: Optional[str] = None
    description: Optional[str] = None
    merchant: Optional[str] = None
    amount: Optional[str] = None
    debit: Optional[str] = None
    credit: Optional[str] = None
    type: Optional[str] = None
    reference_id: Optional[str] = None


class PreviewTransactionRow(BaseModel):
    row_index: int
    transaction_date: Optional[date] = None
    transaction_time: Optional[str] = None
    title: str
    merchant: Optional[str] = None
    description: str
    amount: Optional[Decimal] = None
    transaction_type: Optional[str] = None
    reference_id: Optional[str] = None
    reference_type: Optional[str] = None
    account_info: Optional[str] = None
    payment_method: str = "Bank Transfer"
    suggested_category_id: Optional[UUID] = None
    suggested_category_name: Optional[str] = None
    confidence: Decimal = Decimal("0.00")
    confidence_band: str = "low"  # high | medium | low
    categorization_source: str = "none"
    validation_status: str = "ready"  # ready | needs_review | duplicate | rejected
    direction_ambiguous: bool = False
    review_reasons: List[str] = Field(default_factory=list)
    dedup_reason: Optional[str] = None
    is_duplicate: bool = False
    is_valid: bool = True
    error: Optional[str] = None
    include: bool = True


class StatementPreviewRequest(BaseModel):
    statement_id: UUID
    column_mapping: Optional[ColumnMapping] = None


class ConfirmImportRow(BaseModel):
    transaction_date: date
    transaction_time: Optional[str] = None
    title: str = Field(..., min_length=1, max_length=180)
    amount: Decimal = Field(..., gt=0)
    transaction_type: str = Field(..., pattern=r"^(income|expense)$")
    category_id: Optional[UUID] = None
    merchant: Optional[str] = None
    description: str
    reference_id: Optional[str] = Field(default=None, max_length=64)
    reference_type: Optional[str] = Field(default=None, max_length=24)
    account_info: Optional[str] = Field(default=None, max_length=120)
    payment_method: str = "Bank Transfer"
    needs_review: bool = False
    categorization_source: Optional[str] = None
    categorization_confidence: Optional[Decimal] = None


class ConfirmImportRequest(BaseModel):
    statement_id: UUID
    account_id: Optional[UUID] = None
    rows: List[ConfirmImportRow]
    cancel: bool = False


class ImportBatchOut(BaseModel):
    id: UUID
    statement_id: Optional[UUID] = None
    original_filename: Optional[str] = None
    file_type: Optional[str] = None
    status: str
    total_rows: int
    imported_count: int
    duplicate_count: int
    failed_count: int
    review_count: int
    summary_json: Optional[Dict] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
