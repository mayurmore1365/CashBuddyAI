"""Bank statement parser supporting CSV, XLSX, Google Pay PDFs, and general bank PDFs.

Handles diverse Indian and international bank column layouts, multiple date formats,
separate Debit/Credit columns, signed Amount columns, Cr/Dr suffixes, UPI/bank reference IDs,
running balance exclusion, reconciliation checks, and duplicate fingerprints.
"""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from app.services.pdf_extractors import extract_pdf_statement, parse_flexible_date
from app.utils.money import safe_float_for_chart, to_decimal

DATE_CANDIDATES = [
    "date", "txn date", "transaction date", "value date", "posting date",
    "tran date", "trans date", "booking date",
]
DESC_CANDIDATES = [
    "description", "narration", "particulars", "remarks", "details",
    "transaction remarks", "transaction details", "narrative", "memo",
]
MERCHANT_CANDIDATES = ["merchant", "payee", "counterparty", "party", "vendor", "beneficiary"]
DEBIT_CANDIDATES = ["debit", "withdrawal", "withdrawal amt", "withdrawal amt.", "debit amount", "dr", "paid out"]
CREDIT_CANDIDATES = ["credit", "deposit", "deposit amt", "deposit amt.", "credit amount", "cr", "paid in"]
AMOUNT_CANDIDATES = ["amount", "txn amount", "transaction amount", "value", "net amount", "amt"]
TYPE_CANDIDATES = ["type", "dr/cr", "cr/dr", "transaction type", "txn type", "debit/credit"]
REF_CANDIDATES = [
    "upi transaction id", "upi txn id", "upi ref", "utr", "reference",
    "ref no", "reference no", "ref id", "chq./ref.no.", "chq/ref no", "transaction id", "txn id",
]


def _normalize_col(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip().lower()).replace("_", " ")


def detect_column_mapping(columns: List[str]) -> Dict[str, Optional[str]]:
    norm_map = {_normalize_col(c): c for c in columns}

    def pick(candidates: List[str]) -> Optional[str]:
        for cand in candidates:
            if cand in norm_map:
                return norm_map[cand]
        for cand in candidates:
            for norm, orig in norm_map.items():
                if cand in norm:
                    return orig
        return None

    return {
        "date": pick(DATE_CANDIDATES),
        "description": pick(DESC_CANDIDATES),
        "merchant": pick(MERCHANT_CANDIDATES),
        "debit": pick(DEBIT_CANDIDATES),
        "credit": pick(CREDIT_CANDIDATES),
        "amount": pick(AMOUNT_CANDIDATES),
        "type": pick(TYPE_CANDIDATES),
        "reference_id": pick(REF_CANDIDATES),
    }


def parse_date(raw) -> Optional[date]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw).strip()
    if not s or s.lower() in {"nan", "nat", "none", "-"}:
        return None
    # Strip trailing time
    s_date = re.split(r"[T\s]+(?=\d{2}:\d{2})", s)[0].strip()
    parsed = parse_flexible_date(s_date)
    if parsed:
        return parsed
    try:
        dt = pd.to_datetime(s_date, dayfirst=True, errors="coerce")
        if pd.notna(dt):
            return dt.date()
    except Exception:
        pass
    return None


def _extract_merchant_from_description(desc: str) -> Optional[str]:
    clean = re.sub(r"\s+", " ", (desc or "").strip())
    if not clean:
        return None
    upi_parts = re.split(r"[/|]", clean)
    if clean.upper().startswith("UPI") and len(upi_parts) >= 3:
        for part in upi_parts[1:]:
            p = part.strip()
            if p and not p.isdigit() and len(p) >= 3 and "@" not in p and p.upper() not in {"DR", "CR", "PAY", "UPI"}:
                return p[:80]
    stripped = re.sub(r"\b\d{6,}\b", "", clean).strip(" -:/")
    return stripped[:60] if stripped else clean[:60]


def _find_csv_header_line(raw_lines: List[str]) -> int:
    """Locate the transaction table header line when metadata rows precede a bank CSV."""
    for idx, line in enumerate(raw_lines[:25]):
        low = _normalize_col(line)
        if ("," in line or ";" in line or "\t" in line) and any(
            k in low for k in ("date", "narration", "description", "particulars")
        ) and any(k in low for k in ("amount", "debit", "credit", "withdrawal", "deposit")):
            return idx
    return 0


def _read_tabular_file(file_path: Path, file_type: str) -> Tuple[pd.DataFrame, str]:
    if file_type == "csv":
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = file_path.read_text(encoding=encoding)
                raw_lines = text.splitlines()
                skip_rows = _find_csv_header_line(raw_lines)
                df = pd.read_csv(
                    file_path,
                    encoding=encoding,
                    dtype=str,
                    keep_default_na=False,
                    skiprows=skip_rows,
                )
                df = df.dropna(how="all")
                return _promote_header_row(df), "pandas_csv"
            except UnicodeDecodeError:
                continue
        raise ValueError("Unable to decode CSV file encoding.")
    if file_type == "xlsx":
        df = pd.read_excel(file_path, engine="openpyxl", dtype=str, keep_default_na=False)
        df = df.dropna(how="all")
        return _promote_header_row(df), "openpyxl"
    raise ValueError(f"Unsupported tabular file type: {file_type}")


def _promote_header_row(df: pd.DataFrame) -> pd.DataFrame:
    """Many bank exports include 1-15 metadata rows above the actual table header."""
    cols_lower = " ".join(_normalize_col(c) for c in df.columns)
    if any(k in cols_lower for k in ("date", "amount", "debit", "credit", "narration", "description")):
        return df

    for idx in range(min(15, len(df))):
        row_vals = [str(v).strip() for v in df.iloc[idx].tolist()]
        joined = " ".join(_normalize_col(v) for v in row_vals)
        if any(k in joined for k in ("date", "narration", "description", "particulars")) and any(
            k in joined for k in ("amount", "debit", "credit", "withdrawal", "deposit")
        ):
            new_df = df.iloc[idx + 1:].copy()
            new_df.columns = [v if v else f"Column_{i+1}" for i, v in enumerate(row_vals)]
            return new_df.reset_index(drop=True)
    return df


def compute_reconciliation(rows: List[dict], summary_totals: Optional[dict]) -> Optional[dict]:
    """Compare extracted credits/debits against statement summary totals without altering transactions."""
    if not summary_totals:
        return None
    rep_debit = summary_totals.get("reported_total_debit")
    rep_credit = summary_totals.get("reported_total_credit")
    if rep_debit is None and rep_credit is None:
        return None

    valid_rows = [r for r in rows if r.get("is_valid") and r.get("amount") and r.get("amount") > 0]
    ext_debit = sum((to_decimal(r["amount"]) for r in valid_rows if r.get("transaction_type") == "expense"), Decimal("0.00"))
    ext_credit = sum((to_decimal(r["amount"]) for r in valid_rows if r.get("transaction_type") == "income"), Decimal("0.00"))

    debit_diff = (ext_debit - to_decimal(rep_debit)) if rep_debit is not None else None
    credit_diff = (ext_credit - to_decimal(rep_credit)) if rep_credit is not None else None

    tolerance = Decimal("1.00")
    debit_ok = (debit_diff is None) or (abs(debit_diff) <= tolerance)
    credit_ok = (credit_diff is None) or (abs(credit_diff) <= tolerance)

    status = "matched" if (debit_ok and credit_ok) else "discrepancy"
    return {
        "status": status,
        "reported_total_debit": safe_float_for_chart(rep_debit) if rep_debit is not None else None,
        "extracted_total_debit": safe_float_for_chart(ext_debit),
        "debit_difference": safe_float_for_chart(debit_diff) if debit_diff is not None else None,
        "reported_total_credit": safe_float_for_chart(rep_credit) if rep_credit is not None else None,
        "extracted_total_credit": safe_float_for_chart(ext_credit),
        "credit_difference": safe_float_for_chart(credit_diff) if credit_diff is not None else None,
        "note": summary_totals.get("note"),
        "has_self_transfer_exclusion": bool(summary_totals.get("has_self_transfer_exclusion")),
    }


def parse_statement_file(
    file_path: Path,
    file_type: str,
    custom_mapping: Optional[Dict[str, Optional[str]]] = None,
) -> dict:
    """Parse uploaded CSV, XLSX, or PDF statement into normalized rows and diagnostics."""
    if file_type == "pdf":
        pdf_res = extract_pdf_statement(file_path)
        reconciliation = compute_reconciliation(pdf_res["rows"], pdf_res.get("summary_totals"))
        return {
            "statement_format": pdf_res["statement_format"],
            "extraction_method": pdf_res["extraction_method"],
            "extraction_status": pdf_res["extraction_status"],
            "page_count": pdf_res["page_count"],
            "scanned_pages": pdf_res["scanned_pages"],
            "ocr_used": pdf_res["ocr_used"],
            "ocr_available": pdf_res["ocr_available"],
            "columns": pdf_res["columns"],
            "column_mapping": pdf_res["column_mapping"],
            "rows": pdf_res["rows"],
            "reconciliation": reconciliation,
            "warning": pdf_res["warning"],
        }

    if file_type not in ("csv", "xlsx"):
        raise ValueError(f"Unsupported statement format: {file_type}")

    df, method = _read_tabular_file(file_path, file_type)
    columns = [str(c) for c in df.columns]
    mapping = detect_column_mapping(columns)
    if custom_mapping:
        for k, v in custom_mapping.items():
            if v in columns or v is None:
                mapping[k] = v
    raw_records = df.to_dict(orient="records")

    parsed_rows = []
    for idx, rec in enumerate(raw_records):
        if not any(str(v).strip() for v in rec.values()):
            continue

        date_val = rec.get(mapping.get("date")) if mapping.get("date") else None
        desc_val = str(rec.get(mapping.get("description")) or "").strip() if mapping.get("description") else ""
        merch_val = str(rec.get(mapping.get("merchant")) or "").strip() if mapping.get("merchant") else ""
        debit_val = rec.get(mapping.get("debit")) if mapping.get("debit") else None
        credit_val = rec.get(mapping.get("credit")) if mapping.get("credit") else None
        amt_val = rec.get(mapping.get("amount")) if mapping.get("amount") else None
        type_val = str(rec.get(mapping.get("type")) or "").strip().lower() if mapping.get("type") else ""
        ref_val = str(rec.get(mapping.get("reference_id")) or "").strip() if mapping.get("reference_id") else ""

        tx_date = parse_date(date_val)
        amount: Optional[Decimal] = None
        tx_type: Optional[str] = None
        direction_ambiguous = False
        review_reasons: List[str] = []
        error = None

        d_amt = to_decimal(debit_val, default=Decimal("0.00")) if debit_val not in (None, "") else Decimal("0.00")
        c_amt = to_decimal(credit_val, default=Decimal("0.00")) if credit_val not in (None, "") else Decimal("0.00")

        if mapping.get("debit") or mapping.get("credit"):
            if abs(c_amt) > 0 and abs(d_amt) == 0:
                amount = abs(c_amt)
                tx_type = "income"
            elif abs(d_amt) > 0 and abs(c_amt) == 0:
                amount = abs(d_amt)
                tx_type = "expense"
            elif abs(d_amt) > 0 and abs(c_amt) > 0:
                amount = abs(d_amt)
                tx_type = "expense"
                direction_ambiguous = True
                review_reasons.append("Both debit and credit columns contain values — please verify.")

        if amount is None and amt_val not in (None, ""):
            raw_amt_str = str(amt_val).strip()
            signed = to_decimal(raw_amt_str, default=None)
            if signed is not None and signed != 0:
                if type_val in {"cr", "credit", "income", "deposit"} or raw_amt_str.lower().endswith("cr"):
                    tx_type = "income"
                elif type_val in {"dr", "debit", "expense", "withdrawal"} or raw_amt_str.lower().endswith("dr"):
                    tx_type = "expense"
                elif signed < 0:
                    tx_type = "expense"
                else:
                    if any(w in desc_val.lower() for w in ("salary", "credit", "refund", "received from")):
                        tx_type = "income"
                    else:
                        tx_type = "expense"
                        direction_ambiguous = True
                        review_reasons.append("Unsigned amount without type column — please verify income vs expense.")
                amount = abs(signed)

        if tx_date is None:
            error = "Invalid or missing transaction date"
        elif amount is None or amount <= 0:
            error = "Invalid or zero transaction amount"

        merchant = merch_val or _extract_merchant_from_description(desc_val)
        title = (merchant or desc_val or "Imported Transaction")[:180]
        ref_id = ref_val if ref_val and ref_val.lower() not in {"nan", "none", "-", "--"} else None

        parsed_rows.append({
            "row_index": idx,
            "transaction_date": tx_date,
            "transaction_time": None,
            "title": title,
            "merchant": merchant[:140] if merchant else None,
            "description": desc_val or title,
            "amount": amount,
            "transaction_type": tx_type or "expense",
            "reference_id": ref_id[:64] if ref_id else None,
            "reference_type": "bank_ref" if ref_id else None,
            "account_info": None,
            "payment_method": "UPI" if "upi" in desc_val.lower() else "Bank Transfer",
            "is_valid": error is None,
            "error": error,
            "direction_ambiguous": direction_ambiguous,
            "review_reasons": review_reasons,
        })

    return {
        "statement_format": f"{file_type}_statement",
        "extraction_method": method,
        "extraction_status": "success" if any(r["is_valid"] for r in parsed_rows) else "unsupported_format",
        "page_count": 1,
        "scanned_pages": [],
        "ocr_used": False,
        "ocr_available": False,
        "columns": columns,
        "column_mapping": mapping,
        "rows": parsed_rows,
        "reconciliation": None,
        "warning": None if parsed_rows else "No transaction rows were detected in this file. Check your column mapping.",
    }
