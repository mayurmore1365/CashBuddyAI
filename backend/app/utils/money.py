from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import re
from datetime import date
from typing import Optional

TWO_PLACES = Decimal("0.01")


def to_decimal(value, default: Optional[Decimal] = Decimal("0.00")) -> Decimal:
    """Safely convert numeric or formatted currency strings into Decimal(14, 2)."""
    if value is None:
        if default is not None:
            return default.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        raise ValueError("Amount cannot be empty")
    if isinstance(value, Decimal):
        return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if isinstance(value, int):
        return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    raw = str(value).strip()
    if not raw or raw.lower() in {"nan", "none", "null", "-", "--"}:
        if default is not None:
            return default.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        raise ValueError("Amount cannot be empty")
    # Strip currency symbols, spaces, and thousands separators
    cleaned = re.sub(r"[₹$€£,\s]", "", raw)
    # Handle trailing Cr/Dr indicators
    cleaned = re.sub(r"(?i)(cr|dr)\.?$", "", cleaned).strip()
    # Handle parentheses negative notation (1,200.00)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        return Decimal(cleaned).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        if default is not None:
            return default.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        raise ValueError(f"Invalid monetary amount: {raw}") from exc


def format_inr(amount: Decimal) -> str:
    """Format Decimal using Indian numbering system (e.g. ₹1,25,000.00)."""
    dec = to_decimal(amount)
    negative = dec < 0
    dec = abs(dec)
    whole_str, frac_str = f"{dec:.2f}".split(".")
    if len(whole_str) > 3:
        last3 = whole_str[-3:]
        rest = whole_str[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        formatted = ",".join(parts) + "," + last3
    else:
        formatted = whole_str
    prefix = "-₹" if negative else "₹"
    return f"{prefix}{formatted}.{frac_str}"


def build_dedup_fingerprint(
    tx_date: date,
    amount: Decimal,
    tx_type: str,
    description: str,
    merchant: Optional[str] = None,
    reference_id: Optional[str] = None,
    reference_type: Optional[str] = None,
    occurrence_index: int = 0,
) -> str:
    """Deterministic SHA-256 fingerprint to prevent duplicate transaction imports.

    Priority:
      1. Explicit UPI Transaction ID
      2. Explicit Bank Reference / UTR / Cheque ID
      3. Normalized fallback using date, amount, direction, description (+ occurrence index)
    """
    ref_clean = re.sub(r"[^a-zA-Z0-9]", "", (reference_id or "").strip()).lower()
    if ref_clean and len(ref_clean) >= 6:
        ref_kind = (reference_type or "ref").strip().lower()
        raw = f"ref|{ref_kind}|{ref_clean}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    norm_desc = re.sub(r"\s+", " ", (description or merchant or "").strip().lower())
    norm_amt = f"{to_decimal(amount):.2f}"
    base = f"fb|{tx_date.isoformat()}|{norm_amt}|{tx_type.lower()}|{norm_desc[:120]}"
    if occurrence_index > 0:
        base = f"{base}|occ:{occurrence_index}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def safe_float_for_chart(value: Decimal) -> float:
    """Convert Decimal to float strictly at the JSON chart serialization boundary."""
    return float(to_decimal(value))
