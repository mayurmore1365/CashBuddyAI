from collections import defaultdict
import hashlib
from decimal import Decimal
from pathlib import Path
import re
from typing import Dict, List, Optional
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.transactions import _adjust_balance
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import get_client_ip
from app.core.security import utcnow
from app.ml.categorization_engine import HybridCategorizer
from app.models.finance import FinancialAccount, Transaction
from app.models.imports import StatementImportBatch, UploadedStatement
from app.models.user import User
from app.schemas.imports import (
    ConfirmImportRequest,
    ImportBatchOut,
    PreviewTransactionRow,
    StatementPreviewRequest,
)
from app.services.audit_service import log_event
from app.services.category_service import get_accessible_category
from app.services.notification_service import evaluate_user_alerts
from app.services.recurring_service import try_match_transaction_to_scheduled
from app.services.statement_parser import parse_statement_file
from app.utils.money import build_dedup_fingerprint, to_decimal

router = APIRouter(prefix="/imports", tags=["Bank Statement Imports"])

ALLOWED_EXTENSIONS = {".csv": "csv", ".xlsx": "xlsx", ".pdf": "pdf"}


def _safe_statement_path(stored_filename: str) -> Path:
    """Resolve upload file path securely, preventing path traversal."""
    base = settings.upload_path.resolve()
    safe_name = Path(stored_filename).name
    resolved = (base / safe_name).resolve()
    if resolved.parent != base:
        raise HTTPException(status_code=400, detail="Invalid statement file path.")
    return resolved


def _fallback_base_key(tx_date, amount: Decimal, tx_type: str, description: str, merchant: Optional[str]) -> str:
    norm_desc = re.sub(r"\s+", " ", (description or merchant or "").strip().lower())
    return f"fb|{tx_date.isoformat()}|{to_decimal(amount):.2f}|{tx_type.lower()}|{norm_desc[:120]}"


def _format_metadata_notes(row) -> Optional[str]:
    """Attach optional extracted metadata cleanly into notes without requiring a DB migration."""
    parts = []
    if getattr(row, "reference_id", None):
        label = "UPI Txn ID" if getattr(row, "reference_type", None) == "upi" else "Ref ID"
        parts.append(f"{label}: {row.reference_id}")
    if getattr(row, "transaction_time", None):
        parts.append(f"Time: {row.transaction_time}")
    if getattr(row, "account_info", None):
        parts.append(f"Account: {row.account_info}")
    return " | ".join(parts) if parts else None


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_statement(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_name = Path(file.filename or "statement").name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Please upload a CSV, XLSX, or PDF bank statement.",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    file_type = ALLOWED_EXTENSIONS[ext]
    if file_type == "pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File does not appear to be a valid PDF document.")
    if file_type == "xlsx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="File does not appear to be a valid XLSX spreadsheet.")

    sha256_hash = hashlib.sha256(content).hexdigest()
    stored_name = f"{current_user.id}_{uuid.uuid4().hex}{ext}"
    dest = _safe_statement_path(stored_name)
    dest.write_bytes(content)

    statement = UploadedStatement(
        user_id=current_user.id,
        original_filename=raw_name[:250],
        stored_filename=stored_name,
        file_type=file_type,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
        sha256_hash=sha256_hash,
        status="uploaded",
    )
    db.add(statement)
    # Audit log intentionally omits raw statement contents or personal identifiers
    log_event(
        db, "statement.upload",
        user_id=current_user.id,
        entity_type="statement",
        entity_id=str(statement.id),
        ip_address=get_client_ip(request),
        metadata={"file_type": file_type, "size_bytes": len(content)},
    )
    db.commit()
    db.refresh(statement)

    return _build_preview(db, current_user.id, statement, custom_mapping=None)


def _build_preview(db: Session, user_id: UUID, statement: UploadedStatement, custom_mapping=None) -> dict:
    file_path = _safe_statement_path(statement.stored_filename)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded statement file is no longer available.")

    try:
        parsed = parse_statement_file(file_path, statement.file_type, custom_mapping=custom_mapping)
    except Exception:
        statement.status = "failed"
        statement.error_message = "Could not parse statement file."
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Could not parse this statement file. Please ensure it is a valid, uncorrupted CSV, XLSX, or PDF.",
        )

    valid_parsed_count = sum(1 for r in parsed["rows"] if r.get("is_valid"))
    extraction_status = parsed.get("extraction_status", "success" if valid_parsed_count > 0 else "unsupported_format")
    statement.extraction_method = parsed["extraction_method"]
    statement.column_mapping_json = parsed["column_mapping"]
    statement.error_message = parsed["warning"]
    statement.status = "parsed" if valid_parsed_count > 0 else "failed"
    db.commit()

    # Load existing fingerprints for duplicate detection (scoped strictly to current user)
    existing_fps = {
        fp
        for (fp,) in db.query(Transaction.dedup_fingerprint)
        .filter(Transaction.user_id == user_id, Transaction.dedup_fingerprint.isnot(None))
        .all()
    }

    categorizer = HybridCategorizer(db, user_id)
    seen_ref_fps = set()
    fallback_occ: Dict[str, int] = defaultdict(int)

    preview_rows = []
    ready_count = 0
    dup_count = 0
    rejected_count = 0
    review_count = 0

    for row in parsed["rows"]:
        tx_date = row["transaction_date"]
        amount = row["amount"]
        tx_type = row["transaction_type"]
        is_valid = row["is_valid"]
        ref_id = row.get("reference_id")
        ref_type = row.get("reference_type")
        direction_ambiguous = bool(row.get("direction_ambiguous"))
        review_reasons = list(row.get("review_reasons") or [])
        is_dup = False
        dedup_reason = None

        if is_valid and tx_date and amount:
            if ref_id and len(re.sub(r"[^a-zA-Z0-9]", "", ref_id)) >= 6:
                fp = build_dedup_fingerprint(
                    tx_date, amount, tx_type, row["description"], row["merchant"],
                    reference_id=ref_id, reference_type=ref_type,
                )
                if fp in existing_fps:
                    is_dup = True
                    dedup_reason = f"Already imported (matching {'UPI' if ref_type == 'upi' else 'reference'} ID)"
                elif fp in seen_ref_fps:
                    is_dup = True
                    dedup_reason = f"Duplicate {'UPI' if ref_type == 'upi' else 'reference'} ID within this statement"
                else:
                    seen_ref_fps.add(fp)
            else:
                bkey = _fallback_base_key(tx_date, amount, tx_type, row["description"], row["merchant"])
                occ = fallback_occ[bkey]
                fallback_occ[bkey] += 1
                fp = build_dedup_fingerprint(
                    tx_date, amount, tx_type, row["description"], row["merchant"],
                    occurrence_index=occ,
                )
                if fp in existing_fps:
                    is_dup = True
                    dedup_reason = "Already imported (matching date, amount, type & description)"
        else:
            rejected_count += 1

        cat_res = categorizer.categorize(
            title=row["title"],
            description=row["description"],
            merchant=row["merchant"],
            tx_type=tx_type,
        )

        # Combine parser review reasons with categorization uncertainty
        row_needs_review = False
        if is_valid and not is_dup:
            if direction_ambiguous:
                row_needs_review = True
            if cat_res.needs_review and cat_res.source == "fallback":
                row_needs_review = True
                if "Low category confidence — please select the right category." not in review_reasons:
                    review_reasons.append("Low category confidence — please select the right category.")
            elif cat_res.needs_review and cat_res.confidence_band == "medium":
                row_needs_review = True
                if "Medium category confidence — please confirm the suggested category." not in review_reasons:
                    review_reasons.append("Medium category confidence — please confirm the suggested category.")

        if not is_valid:
            validation_status = "rejected"
        elif is_dup:
            validation_status = "duplicate"
            dup_count += 1
        elif row_needs_review:
            validation_status = "needs_review"
            review_count += 1
        else:
            validation_status = "ready"
            ready_count += 1

        # Never auto-select uncertain/needs_review, duplicate, or rejected rows!
        preview_rows.append(
            PreviewTransactionRow(
                row_index=row["row_index"],
                transaction_date=tx_date,
                transaction_time=row.get("transaction_time"),
                title=row["title"],
                merchant=row["merchant"],
                description=row["description"],
                amount=amount,
                transaction_type=tx_type,
                reference_id=ref_id,
                reference_type=ref_type,
                account_info=row.get("account_info"),
                payment_method=row.get("payment_method") or "Bank Transfer",
                suggested_category_id=cat_res.category_id,
                suggested_category_name=cat_res.category_name,
                confidence=cat_res.confidence,
                confidence_band=cat_res.confidence_band,
                categorization_source=cat_res.source,
                validation_status=validation_status,
                direction_ambiguous=direction_ambiguous,
                review_reasons=review_reasons,
                dedup_reason=dedup_reason,
                is_duplicate=is_dup,
                is_valid=is_valid,
                error=row["error"],
                include=(validation_status == "ready"),
            ).model_dump(mode="json")
        )

    return {
        "statement_id": str(statement.id),
        "original_filename": statement.original_filename,
        "file_type": statement.file_type,
        "statement_format": parsed.get("statement_format", statement.file_type),
        "extraction_method": parsed["extraction_method"],
        "extraction_status": extraction_status,
        "page_count": parsed.get("page_count", 1),
        "scanned_pages": parsed.get("scanned_pages", []),
        "ocr_used": parsed.get("ocr_used", False),
        "ocr_available": parsed.get("ocr_available", False),
        "columns": parsed["columns"],
        "column_mapping": parsed["column_mapping"],
        "reconciliation": parsed.get("reconciliation"),
        "warning": parsed["warning"],
        "ml_status": categorizer.ml_status,
        "summary": {
            "total_rows": len(preview_rows),
            "valid_rows": len(preview_rows) - rejected_count,
            "ready_rows": ready_count,
            "needs_review_rows": review_count,
            "duplicate_rows": dup_count,
            "rejected_rows": rejected_count,
            "invalid_rows": rejected_count,  # backward-compatible alias
        },
        "rows": preview_rows,
    }


@router.post("/preview")
def repreview_statement(
    payload: StatementPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = (
        db.query(UploadedStatement)
        .filter(UploadedStatement.id == payload.statement_id, UploadedStatement.user_id == current_user.id)
        .first()
    )
    if not statement:
        raise HTTPException(status_code=404, detail="Statement not found.")
    mapping = payload.column_mapping.model_dump() if payload.column_mapping else None
    return _build_preview(db, current_user.id, statement, custom_mapping=mapping)


@router.post("/confirm")
def confirm_import(
    payload: ConfirmImportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    statement = (
        db.query(UploadedStatement)
        .filter(UploadedStatement.id == payload.statement_id, UploadedStatement.user_id == current_user.id)
        .first()
    )
    if not statement:
        raise HTTPException(status_code=404, detail="Statement not found.")

    if payload.cancel:
        statement.status = "cancelled"
        batch = StatementImportBatch(
            user_id=current_user.id,
            statement_id=statement.id,
            status="cancelled",
            total_rows=len(payload.rows),
            completed_at=utcnow(),
        )
        db.add(batch)
        db.commit()
        return {"message": "Import cancelled. No transactions were saved.", "imported_count": 0}

    account_id = None
    if payload.account_id:
        acct = db.query(FinancialAccount).filter(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id).first()
        if not acct:
            raise HTTPException(status_code=404, detail="Selected account not found.")
        account_id = acct.id

    batch = StatementImportBatch(
        user_id=current_user.id,
        statement_id=statement.id,
        status="pending",
        total_rows=len(payload.rows),
    )
    db.add(batch)
    db.flush()

    existing_fps = {
        fp
        for (fp,) in db.query(Transaction.dedup_fingerprint)
        .filter(Transaction.user_id == current_user.id, Transaction.dedup_fingerprint.isnot(None))
        .all()
    }
    fallback_occ: Dict[str, int] = defaultdict(int)
    imported_count = 0
    duplicate_count = 0
    failed_count = 0
    review_count = 0
    matched_scheduled_count = 0

    source_label = f"import_{statement.file_type}"

    for row in payload.rows:
        try:
            amt = to_decimal(row.amount)
            if amt <= 0:
                failed_count += 1
                continue

            ref_id = row.reference_id
            ref_type = row.reference_type
            if ref_id and len(re.sub(r"[^a-zA-Z0-9]", "", ref_id)) >= 6:
                fp = build_dedup_fingerprint(
                    row.transaction_date, amt, row.transaction_type, row.description, row.merchant,
                    reference_id=ref_id, reference_type=ref_type,
                )
            else:
                bkey = _fallback_base_key(row.transaction_date, amt, row.transaction_type, row.description, row.merchant)
                occ = fallback_occ[bkey]
                fallback_occ[bkey] += 1
                fp = build_dedup_fingerprint(
                    row.transaction_date, amt, row.transaction_type, row.description, row.merchant,
                    occurrence_index=occ,
                )

            if fp in existing_fps:
                duplicate_count += 1
                continue
            existing_fps.add(fp)

            cat_id = row.category_id
            if cat_id and not get_accessible_category(db, current_user.id, cat_id):
                cat_id = None

            tx = Transaction(
                user_id=current_user.id,
                account_id=account_id,
                category_id=cat_id,
                import_batch_id=batch.id,
                title=row.title.strip()[:180],
                amount=amt,
                transaction_type=row.transaction_type,
                transaction_date=row.transaction_date,
                payment_method=row.payment_method or "Bank Transfer",
                merchant=row.merchant.strip()[:140] if row.merchant else None,
                description=row.description,
                original_description=row.description,
                notes=_format_metadata_notes(row),
                source=source_label,
                categorization_source=row.categorization_source or "keyword",
                categorization_confidence=row.categorization_confidence or Decimal("0.5000"),
                needs_review=row.needs_review,
                dedup_fingerprint=fp,
            )
            db.add(tx)
            db.flush()
            _adjust_balance(db, current_user.id, tx.transaction_type, tx.amount, tx.account_id)
            if try_match_transaction_to_scheduled(db, current_user.id, tx):
                matched_scheduled_count += 1
            imported_count += 1
            if tx.needs_review:
                review_count += 1
        except Exception:
            failed_count += 1

    batch.imported_count = imported_count
    batch.duplicate_count = duplicate_count
    batch.failed_count = failed_count
    batch.review_count = review_count
    batch.status = "completed" if failed_count == 0 else ("partial" if imported_count > 0 else "failed")
    batch.summary_json = {"matched_scheduled_payments": matched_scheduled_count}
    batch.completed_at = utcnow()
    statement.status = "imported" if imported_count > 0 else ("parsed" if duplicate_count > 0 else "failed")

    log_event(
        db, "statement.import_confirmed",
        user_id=current_user.id,
        entity_type="import_batch",
        entity_id=str(batch.id),
        ip_address=get_client_ip(request),
        metadata={"imported": imported_count, "duplicates": duplicate_count, "failed": failed_count},
    )
    db.commit()
    evaluate_user_alerts(db, current_user.id)

    return {
        "batch_id": str(batch.id),
        "status": batch.status,
        "imported_count": imported_count,
        "duplicate_count": duplicate_count,
        "failed_count": failed_count,
        "review_count": review_count,
        "matched_scheduled_payments": matched_scheduled_count,
        "message": f"Imported {imported_count} transaction(s) ({duplicate_count} duplicate(s) skipped, {failed_count} failed).",
    }


@router.get("/history", response_model=List[ImportBatchOut])
def get_import_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    batches = (
        db.query(StatementImportBatch)
        .filter(StatementImportBatch.user_id == current_user.id)
        .order_by(StatementImportBatch.created_at.desc())
        .limit(50)
        .all()
    )
    stmt_map = {
        s.id: s
        for s in db.query(UploadedStatement).filter(UploadedStatement.user_id == current_user.id).all()
    }
    return [
        ImportBatchOut(
            id=b.id,
            statement_id=b.statement_id,
            original_filename=stmt_map[b.statement_id].original_filename if b.statement_id in stmt_map else None,
            file_type=stmt_map[b.statement_id].file_type if b.statement_id in stmt_map else None,
            status=b.status,
            total_rows=b.total_rows,
            imported_count=b.imported_count,
            duplicate_count=b.duplicate_count,
            failed_count=b.failed_count,
            review_count=b.review_count,
            summary_json=b.summary_json,
            created_at=b.created_at,
            completed_at=b.completed_at,
        )
        for b in batches
    ]


@router.get("/statements")
def list_uploaded_statements(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmts = (
        db.query(UploadedStatement)
        .filter(UploadedStatement.user_id == current_user.id, UploadedStatement.deleted_at.is_(None))
        .order_by(UploadedStatement.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(s.id),
            "original_filename": s.original_filename,
            "file_type": s.file_type,
            "file_size_bytes": s.file_size_bytes,
            "status": s.status,
            "extraction_method": s.extraction_method,
            "created_at": s.created_at.isoformat(),
        }
        for s in stmts
    ]


@router.delete("/statements/{statement_id}", status_code=204)
def delete_uploaded_statement(
    statement_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        db.query(UploadedStatement)
        .filter(UploadedStatement.id == statement_id, UploadedStatement.user_id == current_user.id)
        .first()
    )
    if not stmt:
        raise HTTPException(status_code=404, detail="Statement not found.")
    path = _safe_statement_path(stmt.stored_filename)
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    stmt.status = "deleted"
    stmt.deleted_at = utcnow()
    db.commit()
