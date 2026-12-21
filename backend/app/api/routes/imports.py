import hashlib
from decimal import Decimal
from pathlib import Path
from typing import List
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


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_statement(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = Path(file.filename or "statement").name
    ext = Path(filename).suffix.lower()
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

    # Validate basic magic bytes for PDF/XLSX to reject spoofed extensions
    file_type = ALLOWED_EXTENSIONS[ext]
    if file_type == "pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="File does not appear to be a valid PDF document.")
    if file_type == "xlsx" and not content.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="File does not appear to be a valid XLSX spreadsheet.")

    sha256_hash = hashlib.sha256(content).hexdigest()
    stored_name = f"{current_user.id}_{uuid.uuid4().hex}{ext}"
    dest = settings.upload_path / stored_name
    dest.write_bytes(content)

    statement = UploadedStatement(
        user_id=current_user.id,
        original_filename=filename[:250],
        stored_filename=stored_name,
        file_type=file_type,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(content),
        sha256_hash=sha256_hash,
        status="uploaded",
    )
    db.add(statement)
    log_event(db, "statement.upload", user_id=current_user.id, entity_type="statement", entity_id=str(statement.id), ip_address=get_client_ip(request), metadata={"file_type": file_type, "size_bytes": len(content)})
    db.commit()
    db.refresh(statement)

    # Immediately generate initial preview
    return _build_preview(db, current_user.id, statement, custom_mapping=None)


def _build_preview(db: Session, user_id: UUID, statement: UploadedStatement, custom_mapping=None) -> dict:
    file_path = settings.upload_path / statement.stored_filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded statement file is no longer available.")

    try:
        parsed = parse_statement_file(file_path, statement.file_type, custom_mapping=custom_mapping)
    except Exception as exc:
        statement.status = "failed"
        statement.error_message = str(exc)[:400]
        db.commit()
        raise HTTPException(status_code=400, detail=f"Could not parse statement: {exc}")

    statement.extraction_method = parsed["extraction_method"]
    statement.column_mapping_json = parsed["column_mapping"]
    statement.error_message = parsed["warning"]
    statement.status = "parsed" if parsed["rows"] else ("failed" if parsed["extraction_method"] == "ocr_required" else "parsed")
    db.commit()

    # Load existing fingerprints for duplicate detection
    existing_fps = {
        fp
        for (fp,) in db.query(Transaction.dedup_fingerprint)
        .filter(Transaction.user_id == user_id, Transaction.dedup_fingerprint.isnot(None))
        .all()
    }
    # Also check exact date+amount+title tuples for manual entries
    manual_sigs = {
        (t.transaction_date, to_decimal(t.amount), t.transaction_type, t.title.strip().lower()[:60])
        for t in db.query(Transaction).filter(Transaction.user_id == user_id).all()
    }

    categorizer = HybridCategorizer(db, user_id)
    seen_in_batch = set()
    preview_rows = []
    dup_count = 0
    invalid_count = 0
    review_count = 0

    for row in parsed["rows"]:
        tx_date = row["transaction_date"]
        amount = row["amount"]
        tx_type = row["transaction_type"]
        is_valid = row["is_valid"]
        is_dup = False

        if is_valid and tx_date and amount:
            fp = build_dedup_fingerprint(tx_date, amount, tx_type, row["description"], row["merchant"])
            sig = (tx_date, to_decimal(amount), tx_type, row["title"].strip().lower()[:60])
            if fp in existing_fps or fp in seen_in_batch or sig in manual_sigs:
                is_dup = True
                dup_count += 1
            else:
                seen_in_batch.add(fp)
        else:
            invalid_count += 1

        cat_res = categorizer.categorize(
            title=row["title"],
            description=row["description"],
            merchant=row["merchant"],
            tx_type=tx_type,
        )
        if is_valid and not is_dup and cat_res.needs_review:
            review_count += 1

        preview_rows.append(
            PreviewTransactionRow(
                row_index=row["row_index"],
                transaction_date=tx_date,
                title=row["title"],
                merchant=row["merchant"],
                description=row["description"],
                amount=amount,
                transaction_type=tx_type,
                suggested_category_id=cat_res.category_id,
                suggested_category_name=cat_res.category_name,
                confidence=cat_res.confidence,
                confidence_band=cat_res.confidence_band,
                categorization_source=cat_res.source,
                is_duplicate=is_dup,
                is_valid=is_valid,
                error=row["error"],
                include=bool(is_valid and not is_dup),
            ).model_dump(mode="json")
        )

    return {
        "statement_id": str(statement.id),
        "original_filename": statement.original_filename,
        "file_type": statement.file_type,
        "extraction_method": parsed["extraction_method"],
        "columns": parsed["columns"],
        "column_mapping": parsed["column_mapping"],
        "warning": parsed["warning"],
        "ml_status": categorizer.ml_status,
        "summary": {
            "total_rows": len(preview_rows),
            "valid_rows": len(preview_rows) - invalid_count,
            "duplicate_rows": dup_count,
            "invalid_rows": invalid_count,
            "needs_review_rows": review_count,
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
            fp = build_dedup_fingerprint(row.transaction_date, amt, row.transaction_type, row.description, row.merchant)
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
    statement.status = "imported"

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
        "message": f"Imported {imported_count} transactions ({duplicate_count} duplicates skipped, {failed_count} failed).",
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
    path = settings.upload_path / stmt.stored_filename
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass
    stmt.status = "deleted"
    stmt.deleted_at = utcnow()
    db.commit()
