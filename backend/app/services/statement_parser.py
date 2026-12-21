"""Bank statement parser supporting CSV, XLSX, and text-based PDFs.

Handles diverse Indian and international bank column layouts, multiple date formats,
separate Debit/Credit columns, signed Amount columns, Cr/Dr suffixes, and duplicate checks.
Clearly reports scanned PDFs that require OCR instead of silently importing bad data.
"""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

import pandas as pd
from pypdf import PdfReader

from app.utils.money import to_decimal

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

DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
    "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y",
    "%d/%m/%y", "%d-%m-%y", "%m/%d/%Y", "%Y/%m/%d",
    "%d %b %y", "%d-%b-%y",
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
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s_date, fmt).date()
        except ValueError:
            continue
    try:
        parsed = pd.to_datetime(s_date, dayfirst=True, errors="coerce")
        if pd.notna(parsed):
            return parsed.date()
    except Exception:
        pass
    return None


def _extract_merchant_from_description(desc: str) -> Optional[str]:
    clean = re.sub(r"\s+", " ", (desc or "").strip())
    if not clean:
        return None
    # Common Indian UPI narration: UPI/123456/MerchantName/bank@...
    upi_parts = re.split(r"[/|]", clean)
    if clean.upper().startswith("UPI") and len(upi_parts) >= 3:
        for part in upi_parts[1:]:
            p = part.strip()
            if p and not p.isdigit() and len(p) >= 3 and "@" not in p and p.upper() not in {"DR", "CR", "PAY", "UPI"}:
                return p[:80]
    # Remove trailing numbers / refs
    stripped = re.sub(r"\b\d{6,}\b", "", clean).strip(" -:/")
    return stripped[:60] if stripped else clean[:60]


def _read_tabular_file(file_path: Path, file_type: str) -> Tuple[pd.DataFrame, str]:
    if file_type == "csv":
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(file_path, encoding=encoding, dtype=str, keep_default_na=False)
                # Drop completely empty rows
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
    """Many bank exports include 1-10 metadata rows above the actual table header."""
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


def _extract_pdf_rows(file_path: Path) -> Tuple[List[dict], List[str], str, Optional[str]]:
    """Extract transactions from text-based PDF bank statements.

    If little or no extractable text is found, returns an explicit OCR-required status.
    """
    reader = PdfReader(str(file_path))
    full_text_chunks = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        full_text_chunks.append(txt)
    full_text = "\n".join(full_text_chunks).strip()

    if len(full_text) < 40:
        return (
            [],
            [],
            "ocr_required",
            "This PDF appears to be scanned or image-based with no extractable text. "
            "Automatic OCR is not enabled on this server (install Tesseract/pytesseract or upload a CSV/XLSX/text PDF statement).",
        )

    # Pattern matches lines starting with a date, followed by narration and at least one monetary value
    line_pattern = re.compile(
        r"^(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}\s+[A-Za-z]{3}\s+\d{2,4})"
        r"\s+(?P<desc>.+?)\s+"
        r"(?P<amt>[-+]?₹?\s*[\d,]+\.\d{2})\s*(?P<dir>CR|DR|Cr|Dr)?(?:\s+[-+]?₹?\s*[\d,]+\.\d{2})?$"
    )
    rows = []
    for line in full_text.splitlines():
        clean_line = re.sub(r"\s+", " ", line).strip()
        m = line_pattern.match(clean_line)
        if not m:
            continue
        tx_date = m.group("date")
        desc = m.group("desc").strip()
        amt_raw = m.group("amt")
        direction = (m.group("dir") or "").upper()
        tx_type = "income" if direction == "CR" else "expense"
        rows.append({
            "Date": tx_date,
            "Description": desc,
            "Amount": amt_raw,
            "Type": tx_type,
        })

    if not rows:
        return (
            [],
            ["Date", "Description", "Amount", "Type"],
            "pypdf_text",
            "Text was extracted from the PDF, but no standard transaction lines matched automatically. "
            "Please export your bank statement as CSV or XLSX for accurate column mapping.",
        )

    return rows, ["Date", "Description", "Amount", "Type"], "pypdf_text", None


def parse_statement_file(
    file_path: Path,
    file_type: str,
    custom_mapping: Optional[Dict[str, Optional[str]]] = None,
) -> dict:
    """Parse uploaded statement and return normalized rows, columns, mapping, and diagnostics."""
    if file_type in ("csv", "xlsx"):
        df, method = _read_tabular_file(file_path, file_type)
        columns = [str(c) for c in df.columns]
        mapping = detect_column_mapping(columns)
        if custom_mapping:
            for k, v in custom_mapping.items():
                if v in columns or v is None:
                    mapping[k] = v
        raw_records = df.to_dict(orient="records")
        warning = None
    elif file_type == "pdf":
        raw_records, columns, method, warning = _extract_pdf_rows(file_path)
        mapping = detect_column_mapping(columns) if columns else {}
        if method == "ocr_required":
            return {
                "extraction_method": method,
                "columns": [],
                "column_mapping": {},
                "rows": [],
                "warning": warning,
            }
    else:
        raise ValueError(f"Unsupported statement format: {file_type}")

    parsed_rows = []
    for idx, rec in enumerate(raw_records):
        date_val = rec.get(mapping.get("date")) if mapping.get("date") else None
        desc_val = str(rec.get(mapping.get("description")) or "").strip() if mapping.get("description") else ""
        merch_val = str(rec.get(mapping.get("merchant")) or "").strip() if mapping.get("merchant") else ""
        debit_val = rec.get(mapping.get("debit")) if mapping.get("debit") else None
        credit_val = rec.get(mapping.get("credit")) if mapping.get("credit") else None
        amt_val = rec.get(mapping.get("amount")) if mapping.get("amount") else None
        type_val = str(rec.get(mapping.get("type")) or "").strip().lower() if mapping.get("type") else ""

        tx_date = parse_date(date_val)
        amount: Optional[Decimal] = None
        tx_type: Optional[str] = None
        error = None

        # Skip totally blank trailing lines
        if not any(str(v).strip() for v in rec.values()):
            continue

        # Determine amount & type (Debit/Credit columns take precedence over Amount)
        d_amt = to_decimal(debit_val, default=Decimal("0.00")) if debit_val not in (None, "") else Decimal("0.00")
        c_amt = to_decimal(credit_val, default=Decimal("0.00")) if credit_val not in (None, "") else Decimal("0.00")

        if mapping.get("debit") or mapping.get("credit"):
            if abs(c_amt) > 0 and abs(d_amt) == 0:
                amount = abs(c_amt)
                tx_type = "income"
            elif abs(d_amt) > 0:
                amount = abs(d_amt)
                tx_type = "expense"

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
                    tx_type = "income" if "salary" in desc_val.lower() or "credit" in desc_val.lower() or "refund" in desc_val.lower() else "expense"
                amount = abs(signed)

        if tx_date is None:
            error = "Invalid or missing transaction date"
        elif amount is None or amount <= 0:
            error = "Invalid or zero transaction amount"

        merchant = merch_val or _extract_merchant_from_description(desc_val)
        title = (merchant or desc_val or "Imported Transaction")[:180]

        parsed_rows.append({
            "row_index": idx,
            "transaction_date": tx_date,
            "title": title,
            "merchant": merchant[:140] if merchant else None,
            "description": desc_val or title,
            "amount": amount,
            "transaction_type": tx_type or "expense",
            "is_valid": error is None,
            "error": error,
        })

    return {
        "extraction_method": method,
        "columns": columns,
        "column_mapping": mapping,
        "rows": parsed_rows,
        "warning": warning,
    }
