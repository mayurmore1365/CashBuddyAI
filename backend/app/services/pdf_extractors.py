"""Layered PDF bank & UPI statement extractor.

Supports:
  1. Selectable-text PDFs via pypdf (both plain and layout-aware extraction modes).
  2. Optional OCR fallback for scanned / mixed image-based pages when pytesseract
     + a PDF renderer (pdf2image or PyMuPDF) + Tesseract binary are installed.
  3. Dedicated reusable Google Pay statement block parser (multi-line, multi-page,
     cross-page boundary stitching, whole & decimal INR amounts, Paid to / Received from,
     UPI Transaction ID extraction, summary total extraction for reconciliation).
  4. Flexible Indian bank statement PDF parser using column positions so separate
     Debit / Credit / Balance columns are never confused with running balances.

Privacy: This module never logs raw PDF contents, account numbers, UPI IDs, or names.
"""

from datetime import date, datetime
from decimal import Decimal
import importlib.util
from pathlib import Path
import re
import shutil
from typing import Dict, List, Optional, Tuple

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.utils.money import to_decimal

# ---------------------------------------------------------------------------
# Shared regex primitives
# ---------------------------------------------------------------------------

DATE_STR_FORMATS = [
    "%d %b, %Y", "%d %b,%Y", "%d %b %Y",
    "%d %B, %Y", "%d %B,%Y", "%d %B %Y",
    "%b %d, %Y", "%b %d %Y",
    "%d-%b-%Y", "%d-%B-%Y", "%d-%b-%y", "%d %b %y",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
    "%Y-%m-%d", "%Y/%m/%d",
]

MONTH_NAMES_PATTERN = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*"

# Matches dates at the start of a line or standalone cell
DATE_TOKEN_RE = re.compile(
    rf"^(?P<date>"
    rf"\d{{1,2}}\s+{MONTH_NAMES_PATTERN},?\s+\d{{2,4}}"
    rf"|{MONTH_NAMES_PATTERN}\s+\d{{1,2}},?\s+\d{{4}}"
    rf"|\d{{1,2}}[-/\.]\d{{1,2}}[-/\.]\d{{2,4}}"
    rf"|\d{{4}}[-/\.]\d{{1,2}}[-/\.]\d{{1,2}}"
    rf"|\d{{1,2}}[-/]{MONTH_NAMES_PATTERN}[-/]\d{{2,4}}"
    rf")(?:\s+(?P<rest>.*))?$",
    re.IGNORECASE,
)

TIME_ONLY_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|am|pm)?$")
TIME_IN_LINE_RE = re.compile(r"\b(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|am|pm)?)\b")

# Currency amount pattern supporting Indian grouping (1,25,000), uncomma'd 4+ digits (1250),
# whole numbers (₹450), and decimals (450.50). Requires at least one comma in the grouped branch
# so 1250 is matched completely as 1250 rather than 125.
NUM_GROUP_OR_PLAIN = r"(?:\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
NUM_GROUP_OR_PLAIN_DEC = r"(?:\d{1,3}(?:,\d{2,3})+\.\d{2}|\d+\.\d{2})"

AMOUNT_WITH_SYMBOL_RE = re.compile(
    rf"(?P<sign>[-+])?\s*(?:₹|Rs\.?|INR)\s*(?P<num>{NUM_GROUP_OR_PLAIN})(?:\s*(?P<dir>CR|DR|Cr|Dr)\.?)?",
    re.IGNORECASE,
)
AMOUNT_DECIMAL_RE = re.compile(
    rf"(?P<paren_open>\()?\s*(?P<sign>[-+])?\s*(?:₹|Rs\.?|INR)?\s*(?P<num>{NUM_GROUP_OR_PLAIN_DEC})\s*(?P<paren_close>\))?(?:\s*(?P<dir>CR|DR|Cr|Dr)\.?)?",
    re.IGNORECASE,
)

UPI_TXN_ID_RE = re.compile(
    r"(?:UPI\s*(?:Transaction|Txn|Ref(?:erence)?)\s*(?:ID|No\.?|Number)?)\s*[:\-]?\s*([A-Za-z0-9]{6,32})",
    re.IGNORECASE,
)
BANK_REF_ID_RE = re.compile(
    r"\b(?:UTR|Ref(?:erence)?\s*(?:No\.?|ID|#)|Chq\.?\s*No\.?|IMPS|NEFT|RTGS)[:/\-\s]+([A-Za-z0-9]{6,32})",
    re.IGNORECASE,
)

# Noise / header / footer lines to skip when stitching blocks
NOISE_LINE_RE = re.compile(
    r"^(?:"
    r"page\s+\d+(?:\s+of\s+\d+)?"
    r"|date\s*&\s*time\b.*transaction\s+details\b.*"
    r"|transaction\s+statement(?:\s+period)?\b.*"
    r"|note\s*:.*"
    r"|self\s+transfers?\s+(?:are|is)\s+not\s+included.*"
    r"|statement\s+(?:generated|summary|period|for)\b.*"
    r"|this\s+is\s+a\s+(?:computer|system)\s+generated.*"
    r"|end\s+of\s+statement.*"
    r"|google\s+pay(?:\s+transaction\s+statement)?\s*$"
    r"|gpay\s+transaction\s+statement\s*$"
    r"|customer\s+care\b.*"
    r"|for\s+any\s+(?:queries|discrepancies)\b.*"
    r"|opening\s+balance\b.*"
    r"|closing\s+balance\b.*"
    r"|brought\s+forward\b.*"
    r"|carried\s+forward\b.*"
    r")$",
    re.IGNORECASE,
)

GPay_SUMMARY_SENT_RE = re.compile(
    rf"(?:Total\s+(?:amount\s+)?sent|Total\s+(?:debits?|paid|money\s+sent))\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*({NUM_GROUP_OR_PLAIN})",
    re.IGNORECASE,
)
GPay_SUMMARY_RECV_RE = re.compile(
    rf"(?:Total\s+(?:amount\s+)?received|Total\s+(?:credits?|money\s+received))\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*({NUM_GROUP_OR_PLAIN})",
    re.IGNORECASE,
)


def parse_flexible_date(raw: str) -> Optional[date]:
    if not raw:
        return None
    s = re.sub(r"\s+", " ", str(raw).strip())
    # Normalize "Sept" -> "Sep" and "31 Oct,2026" -> "31 Oct, 2026"
    s = re.sub(r"\bSept\b", "Sep", s, flags=re.IGNORECASE)
    s = re.sub(r",(\d{4})", r", \1", s)
    # Remove ordinal suffixes (1st, 2nd, 3rd, 4th)
    s = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", r"\1", s, flags=re.IGNORECASE)
    for fmt in DATE_STR_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _normalize_time(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = re.sub(r"\s+", " ", raw.strip()).upper()
    if TIME_ONLY_RE.match(s):
        return s
    return None


def _ocr_capabilities() -> Dict[str, bool]:
    has_pytesseract = bool(importlib.util.find_spec("pytesseract"))
    has_pil = bool(importlib.util.find_spec("PIL"))
    has_renderer = bool(importlib.util.find_spec("pdf2image") or importlib.util.find_spec("fitz"))
    has_binary = shutil.which("tesseract") is not None
    return {
        "available": has_pytesseract and has_pil and has_renderer and has_binary,
        "pytesseract": has_pytesseract,
        "tesseract_binary": has_binary,
        "renderer": has_renderer,
    }


def _try_ocr_pages(file_path: Path, page_indices: List[int]) -> Tuple[Dict[int, str], bool]:
    """Attempt OCR ONLY on scanned pages when optional OCR dependencies are available."""
    caps = _ocr_capabilities()
    if not caps["available"] or not page_indices:
        return {}, False
    results: Dict[int, str] = {}
    try:
        import pytesseract
        if importlib.util.find_spec("fitz"):
            import fitz
            from PIL import Image
            import io

            doc = fitz.open(str(file_path))
            for idx in page_indices:
                page = doc[idx]
                pix = page.get_pixmap(dpi=220)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                results[idx] = pytesseract.image_to_string(img) or ""
            doc.close()
            return results, True
        if importlib.util.find_spec("pdf2image"):
            from pdf2image import convert_from_path

            for idx in page_indices:
                imgs = convert_from_path(str(file_path), dpi=220, first_page=idx + 1, last_page=idx + 1)
                if imgs:
                    results[idx] = pytesseract.image_to_string(imgs[0]) or ""
            return results, True
    except Exception:
        return {}, False
    return {}, False


def _extract_pdf_pages(file_path: Path) -> dict:
    """Read PDF safely, detect encrypted/corrupt/empty/scanned/mixed PDFs."""
    try:
        reader = PdfReader(str(file_path))
    except PdfReadError:
        return {
            "status": "corrupt_pdf",
            "page_count": 0,
            "plain_pages": [],
            "layout_pages": [],
            "scanned_pages": [],
            "ocr_used": False,
            "ocr_available": _ocr_capabilities()["available"],
            "error": "This PDF file appears to be corrupted or unreadable. Please re-download the original statement from your bank or app.",
        }
    except Exception:
        return {
            "status": "corrupt_pdf",
            "page_count": 0,
            "plain_pages": [],
            "layout_pages": [],
            "scanned_pages": [],
            "ocr_used": False,
            "ocr_available": _ocr_capabilities()["available"],
            "error": "Unable to open this PDF document. Please verify the file is valid and try again.",
        }

    if reader.is_encrypted:
        # Try empty password (some PDFs set owner restrictions only)
        try:
            res = reader.decrypt("")
            if res == 0:
                return {
                    "status": "password_protected",
                    "page_count": 0,
                    "plain_pages": [],
                    "layout_pages": [],
                    "scanned_pages": [],
                    "ocr_used": False,
                    "ocr_available": _ocr_capabilities()["available"],
                    "error": "This PDF is password-protected. Please unlock it (export/print an unlocked copy) or upload a CSV/XLSX statement.",
                }
        except Exception:
            return {
                "status": "password_protected",
                "page_count": 0,
                "plain_pages": [],
                "layout_pages": [],
                "scanned_pages": [],
                "ocr_used": False,
                "ocr_available": _ocr_capabilities()["available"],
                "error": "This PDF is password-protected. Please unlock it or upload a CSV/XLSX statement.",
            }

    try:
        num_pages = len(reader.pages)
    except Exception:
        return {
            "status": "corrupt_pdf",
            "page_count": 0,
            "plain_pages": [],
            "layout_pages": [],
            "scanned_pages": [],
            "ocr_used": False,
            "ocr_available": _ocr_capabilities()["available"],
            "error": "Could not read pages from this PDF document.",
        }

    if num_pages == 0:
        return {
            "status": "empty_pdf",
            "page_count": 0,
            "plain_pages": [],
            "layout_pages": [],
            "scanned_pages": [],
            "ocr_used": False,
            "ocr_available": _ocr_capabilities()["available"],
            "error": "This PDF has no pages. Please upload a valid bank or Google Pay statement.",
        }

    plain_pages: List[str] = []
    layout_pages: List[str] = []
    scanned_pages: List[int] = []

    for idx, page in enumerate(reader.pages):
        try:
            p_txt = page.extract_text() or ""
        except Exception:
            p_txt = ""
        try:
            l_txt = page.extract_text(extraction_mode="layout") or p_txt
        except Exception:
            l_txt = p_txt
        plain_pages.append(p_txt)
        layout_pages.append(l_txt)
        if len(p_txt.strip()) < 25:
            scanned_pages.append(idx)

    ocr_used = False
    ocr_available = _ocr_capabilities()["available"]
    if scanned_pages:
        ocr_map, ocr_used = _try_ocr_pages(file_path, scanned_pages)
        if ocr_used:
            for idx, txt in ocr_map.items():
                if txt.strip():
                    plain_pages[idx] = txt
                    layout_pages[idx] = txt
            scanned_pages = [idx for idx in scanned_pages if len(plain_pages[idx].strip()) < 25]

    total_chars = sum(len(p.strip()) for p in plain_pages)
    if total_chars == 0:
        return {
            "status": "empty_pdf",
            "page_count": num_pages,
            "plain_pages": plain_pages,
            "layout_pages": layout_pages,
            "scanned_pages": scanned_pages,
            "ocr_used": ocr_used,
            "ocr_available": ocr_available,
            "error": (
                "No selectable text was found in this PDF. It appears to be scanned or image-based. "
                "OCR is not installed on this server; please upload the original digital PDF from Google Pay / your bank, or a CSV/XLSX export."
                if not ocr_available
                else "No readable text could be extracted even after OCR."
            ),
        }

    if total_chars < 40 and scanned_pages:
        return {
            "status": "ocr_required",
            "page_count": num_pages,
            "plain_pages": plain_pages,
            "layout_pages": layout_pages,
            "scanned_pages": scanned_pages,
            "ocr_used": ocr_used,
            "ocr_available": ocr_available,
            "error": (
                "This PDF appears to be scanned or image-based with almost no selectable text. "
                "Automatic OCR is not enabled on this server; please download the original digital PDF or export as CSV/XLSX."
            ),
        }

    return {
        "status": "ok",
        "page_count": num_pages,
        "plain_pages": plain_pages,
        "layout_pages": layout_pages,
        "scanned_pages": scanned_pages,
        "ocr_used": ocr_used,
        "ocr_available": ocr_available,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Google Pay Statement Detection & Multi-line Block Parser
# ---------------------------------------------------------------------------

def _is_google_pay_statement(full_text: str) -> bool:
    low = full_text.lower()
    score = 0
    if "google pay" in low or "gpay" in low:
        score += 3
    if "transaction statement period" in low:
        score += 2
    if "upi transaction id" in low:
        score += 2
    if re.search(r"\bpaid\s+to\b", low):
        score += 1
    if re.search(r"\breceived\s+from\b", low):
        score += 1
    if "self transfer" in low or "total sent" in low or "total received" in low:
        score += 1
    return score >= 3


def _extract_gpay_summary(full_text: str) -> dict:
    """Extract statement summary totals (never turned into transactions)."""
    total_sent = None
    total_received = None
    # Restrict summary scan to header/first chunk + summary lines to avoid grabbing transaction lines
    header_lines = []
    for line in full_text.splitlines():
        if re.search(r"\b(?:total\s+(?:amount\s+)?(?:sent|received|debits?|credits?|paid|money)|self\s+transfer)\b", line, re.IGNORECASE):
            header_lines.append(line)
    summary_blob = "\n".join(header_lines)

    m_sent = GPay_SUMMARY_SENT_RE.search(summary_blob)
    if m_sent:
        total_sent = to_decimal(m_sent.group(1), default=None)
    m_recv = GPay_SUMMARY_RECV_RE.search(summary_blob)
    if m_recv:
        total_received = to_decimal(m_recv.group(1), default=None)

    has_self_transfer_note = bool(re.search(r"self\s+transfers?\s+(?:are|is)\s+not\s+included", full_text, re.IGNORECASE))
    if total_sent is None and total_received is None:
        return {}
    return {
        "reported_total_debit": total_sent,
        "reported_total_credit": total_received,
        "note": "Google Pay summary totals exclude self transfers between your own accounts." if has_self_transfer_note else None,
        "has_self_transfer_exclusion": has_self_transfer_note,
    }


def _strip_trailing_gpay_amount(text: str) -> Tuple[str, Optional[Decimal]]:
    """Extract a trailing currency amount from a Google Pay line, preserving counterparty text."""
    matches = list(AMOUNT_WITH_SYMBOL_RE.finditer(text))
    if matches:
        last = matches[-1]
        # Must be near the end of the line or separated by multiple spaces
        trailing = text[last.end():].strip()
        if not trailing:
            amt = to_decimal(last.group("num"), default=None)
            return text[:last.start()].strip(), amt
    # Also support bare decimal/whole amount at end of line after 2+ spaces (layout mode without ₹ glyph)
    m_bare = re.search(rf"\s{{2,}}([-+]?{NUM_GROUP_OR_PLAIN})\s*$", text)
    if m_bare:
        amt = to_decimal(m_bare.group(1), default=None)
        if amt is not None and amt > 0:
            return text[:m_bare.start()].strip(), amt
    return text.strip(), None


def _clean_gpay_merchant(detail_line: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (tx_type, merchant, cleaned_description) for a Paid to / Received from line."""
    s = re.sub(r"\s+", " ", detail_line).strip()
    m_paid = re.match(r"^Paid\s+to\s+(.+)$", s, re.IGNORECASE)
    if m_paid:
        target = m_paid.group(1).strip(" -:")
        # Avoid mistaking bank-account metadata ("Paid to HDFC Bank 1234") as primary line
        return "expense", target[:140] if target else None, s
    m_recv = re.match(r"^Received\s+from\s+(.+)$", s, re.IGNORECASE)
    if m_recv:
        sender = m_recv.group(1).strip(" -:")
        return "income", sender[:140] if sender else None, s
    m_self = re.match(r"^Self\s+transfer\s*(?:to|from)?\s*(.*)$", s, re.IGNORECASE)
    if m_self:
        label = m_self.group(0).strip()
        return None, (m_self.group(1).strip() or "Self Transfer")[:140], label
    return None, None, s


def _is_account_detail_line(line: str) -> bool:
    """Identify secondary bank account lines like 'Paid by HDFC Bank 1234' or 'Paid to Axis Bank XXXX5678'."""
    low = line.lower().strip()
    if re.match(r"^(?:paid\s+by|debited\s+from|credited\s+to|from\s+account|to\s+account|sent\s+from)\b", low):
        return True
    if re.match(r"^paid\s+to\s+.*(?:bank|xxxx|\*{2,}|\d{4}\s*$)", low) and re.search(r"\bbank\b|xxxx|\*{2,}", low):
        return True
    return False


def _is_gpay_summary_line(line: str) -> bool:
    return bool(re.match(
        r"^(?:total\s+(?:amount\s+)?(?:sent|received|debits?|credits?|paid|money)|summary|period\s*:|sent\s*:|received\s*:)",
        line.strip(),
        re.IGNORECASE,
    ))


def _parse_gpay_blocks(layout_pages: List[str], plain_pages: List[str]) -> Tuple[List[dict], dict]:
    """Parse Google Pay statement blocks across pages (handles cross-page splits)."""
    # Stitch lines across all pages, dropping page headers/footers/summary lines
    raw_text_for_summary = "\n".join(plain_pages)
    summary_info = _extract_gpay_summary(raw_text_for_summary)

    # Prefer layout pages so amount columns stay cleanly right-aligned on the same line
    source_pages = layout_pages if any(p.strip() for p in layout_pages) else plain_pages
    lines: List[str] = []
    for page_text in source_pages:
        for line in page_text.splitlines():
            clean = line.rstrip()
            stripped = re.sub(r"\s+", " ", clean).strip()
            if not stripped:
                continue
            if NOISE_LINE_RE.match(stripped) or _is_gpay_summary_line(stripped):
                continue
            # Skip standalone header labels
            if stripped.lower() in {"date & time", "date", "time", "transaction details", "amount", "details", "description"}:
                continue
            # Skip standalone page indicator like "1 / 3" or "2 of 5"
            if re.match(r"^\d{1,3}\s*(?:/|of)\s*\d{1,3}$", stripped, re.IGNORECASE):
                continue
            lines.append(clean)

    # Group lines into transaction blocks anchored by a leading date token
    blocks: List[Tuple[date, str, List[str]]] = []
    curr_date: Optional[date] = None
    curr_first_rest = ""
    curr_lines: List[str] = []

    for line in lines:
        stripped = line.strip()
        m_date = DATE_TOKEN_RE.match(stripped)
        if m_date:
            parsed_d = parse_flexible_date(m_date.group("date"))
            # Guard against false date matches in free text
            if parsed_d and 2000 <= parsed_d.year <= 2100:
                rest = (m_date.group("rest") or "").strip()
                # If this line is actually a statement period range (e.g. "01 Oct, 2026 - 31 Oct, 2026"), ignore it
                if re.search(rf"^\s*(?:[-–—]|to\b)\s*(?:\d{{1,2}}\s+{MONTH_NAMES_PATTERN}|\d{{1,2}}[-/\.]\d{{1,2}}[-/\.]\d{{2,4}}|\d{{4}}[-/\.]\d{{1,2}}[-/\.]\d{{1,2}})", rest, re.IGNORECASE):
                    continue
                if curr_date is not None:
                    blocks.append((curr_date, curr_first_rest, curr_lines))
                curr_date = parsed_d
                curr_first_rest = rest
                curr_lines = []
                continue
        if curr_date is not None:
            curr_lines.append(line)

    if curr_date is not None:
        blocks.append((curr_date, curr_first_rest, curr_lines))

    parsed_rows: List[dict] = []
    for idx, (tx_date, first_rest, cont_lines) in enumerate(blocks):
        tx_time: Optional[str] = None
        amount: Optional[Decimal] = None
        tx_type: Optional[str] = None
        merchant: Optional[str] = None
        primary_desc: Optional[str] = None
        upi_txn_id: Optional[str] = None
        account_info: Optional[str] = None
        review_reasons: List[str] = []
        extra_desc_parts: List[str] = []

        all_block_lines = ([first_rest] if first_rest else []) + cont_lines
        for raw_ln in all_block_lines:
            ln_norm = re.sub(r"\s+", " ", raw_ln).strip()
            if not ln_norm:
                continue

            # Check for embedded/standalone time
            if tx_time is None:
                norm_t = _normalize_time(ln_norm)
                if norm_t:
                    tx_time = norm_t
                    continue
                # Time prefix on same line (e.g. "08:15 PM   Paid to Swiggy   ₹450")
                m_tprefix = re.match(r"^(\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|am|pm)?)\s+(.*)$", ln_norm)
                if m_tprefix:
                    tx_time = _normalize_time(m_tprefix.group(1))
                    ln_norm = m_tprefix.group(2).strip()
                    raw_ln = raw_ln[raw_ln.find(ln_norm):] if ln_norm else ""
                    if not ln_norm:
                        continue

            # Extract UPI Transaction ID (never treat as amount!)
            m_upi = UPI_TXN_ID_RE.search(ln_norm)
            if m_upi:
                upi_txn_id = m_upi.group(1).strip()
                # Strip the UPI ID segment from raw_ln so layout spacing is preserved
                raw_wo_upi = UPI_TXN_ID_RE.sub("", raw_ln).strip(" |,-")
                if not raw_wo_upi:
                    continue
                ln_norm = re.sub(r"\s+", " ", raw_wo_upi).strip()
                raw_ln = raw_wo_upi

            # Extract bank / account info line (keep out of title/description)
            if _is_account_detail_line(ln_norm):
                leftover_raw, found_amt = _strip_trailing_gpay_amount(raw_ln)
                if found_amt is not None and amount is None and found_amt > 0:
                    amount = found_amt
                acct_clean = re.sub(r"\s+", " ", leftover_raw).strip()
                if acct_clean and not account_info:
                    account_info = acct_clean[:120]
                continue

            # Extract standalone amount line
            m_amt_only = AMOUNT_WITH_SYMBOL_RE.fullmatch(ln_norm)
            if m_amt_only:
                if amount is None:
                    amount = to_decimal(m_amt_only.group("num"), default=None)
                continue

            # Extract trailing amount from detail line
            text_wo_amt, found_amt = _strip_trailing_gpay_amount(raw_ln)
            if found_amt is not None and amount is None and found_amt > 0:
                amount = found_amt
            clean_detail = re.sub(r"\s+", " ", text_wo_amt).strip()
            if not clean_detail:
                continue

            # Strip trailing standalone time accidentally left after stripping amount
            if tx_time is None and _normalize_time(clean_detail):
                tx_time = _normalize_time(clean_detail)
                continue

            # Detect primary counterparty line ("Paid to ..." / "Received from ...")
            if primary_desc is None:
                cand_type, cand_merch, cand_desc = _clean_gpay_merchant(clean_detail)
                if cand_type is not None or cand_merch is not None:
                    tx_type = cand_type
                    merchant = cand_merch
                    primary_desc = cand_desc
                    if cand_type is None:
                        review_reasons.append("Self transfer or ambiguous direction — verify whether to import as income/expense.")
                    continue
                extra_desc_parts.append(clean_detail)
            else:
                # Ignore duplicate UPI ID fragments or bank metadata
                if not re.match(r"^(?:upi\s*id|@|paid\s+on\b)", clean_detail, re.IGNORECASE):
                    # Wrapped counterparty continuation (if previous line was short "Paid to Acme")
                    if len(extra_desc_parts) == 0 and not re.search(r"^\d{6,}$", clean_detail):
                        extra_desc_parts.append(clean_detail)

        # Build final description & title
        if primary_desc:
            description = primary_desc
            if extra_desc_parts and len(extra_desc_parts[0]) <= 50 and "@" not in extra_desc_parts[0]:
                # Keep merchant concise if line wrapped
                if merchant and len(merchant) < 25 and not re.search(r"\b(bank|account|upi)\b", extra_desc_parts[0], re.IGNORECASE):
                    description = f"{primary_desc} {extra_desc_parts[0]}"
                    merchant = f"{merchant} {extra_desc_parts[0]}"[:140]
        elif extra_desc_parts:
            description = " ".join(extra_desc_parts)[:240]
            merchant = extra_desc_parts[0][:140]
        else:
            description = ""

        # Skip incomplete non-transaction date fragments (no amount AND no counterparty/UPI ID)
        if amount is None and not upi_txn_id and not primary_desc:
            continue

        error = None
        if amount is None or amount <= 0:
            error = "Missing or invalid transaction amount"
        elif not description:
            error = "Missing transaction description or counterparty"

        direction_ambiguous = False
        if tx_type is None and error is None:
            direction_ambiguous = True
            tx_type = "expense"
            if "Could not confirm debit/credit direction — please verify transaction type." not in review_reasons:
                review_reasons.append("Could not confirm debit/credit direction — please verify transaction type.")

        # Ensure self-transfers are flagged for review
        if description.lower().startswith("self transfer"):
            direction_ambiguous = True

        title = (merchant or description or "Google Pay Transaction")[:180]
        parsed_rows.append({
            "row_index": idx,
            "transaction_date": tx_date,
            "transaction_time": tx_time,
            "title": title,
            "merchant": merchant,
            "description": description or title,
            "amount": amount,
            "transaction_type": tx_type or "expense",
            "reference_id": upi_txn_id,
            "reference_type": "upi" if upi_txn_id else None,
            "account_info": account_info,
            "payment_method": "UPI",
            "is_valid": error is None,
            "error": error,
            "direction_ambiguous": direction_ambiguous,
            "review_reasons": review_reasons,
        })

    return parsed_rows, summary_info


# ---------------------------------------------------------------------------
# General Indian Bank Statement PDF Parser (Layout Column-Aware)
# ---------------------------------------------------------------------------

BANK_COL_ALIASES = {
    "date": ["transaction date", "txn date", "tran date", "trans date", "value date", "posting date", "date"],
    "description": ["transaction remarks", "transaction details", "particulars", "narration", "description", "remarks", "details"],
    "debit": ["withdrawal amt.", "withdrawal amt", "withdrawal amount", "debit amount", "withdrawal", "debit", "paid out", "paid"],
    "credit": ["deposit amt.", "deposit amt", "deposit amount", "credit amount", "deposit", "credit", "paid in", "received"],
    "amount": ["transaction amount", "txn amount", "net amount", "amount", "amt"],
    "type": ["dr/cr", "cr/dr", "transaction type", "txn type", "debit/credit", "type"],
    "balance": ["closing balance", "running balance", "available balance", "balance"],
}


def _find_bank_header_spans(lines: List[str]) -> Optional[Tuple[int, Dict[str, Tuple[int, int]]]]:
    """Locate the table header row in layout-mode text and compute horizontal spans for columns."""
    for idx, line in enumerate(lines[:60]):
        low = line.lower()
        has_date = bool(re.search(r"\bdate\b", low))
        has_desc = bool(re.search(r"\b(?:narration|particulars|description|remarks|details)\b", low))
        has_money = bool(re.search(r"\b(?:debit|withdrawal|credit|deposit|amount|paid)\b", low))
        if not (has_date and (has_desc or has_money) and has_money):
            continue

        found: List[Tuple[str, int, int]] = []
        used_ranges: List[Tuple[int, int]] = []
        for col_key, aliases in BANK_COL_ALIASES.items():
            best_match = None
            for alias in aliases:
                m = re.search(rf"\b{re.escape(alias)}\b", low)
                if m:
                    span = m.span()
                    if any(not (span[1] <= r[0] or span[0] >= r[1]) for r in used_ranges):
                        continue
                    best_match = span
                    break
            if best_match:
                found.append((col_key, best_match[0], best_match[1]))
                used_ranges.append(best_match)

        if "date" in [f[0] for f in found] and len(found) >= 3:
            found.sort(key=lambda x: x[1])
            spans: Dict[str, Tuple[int, int]] = {}
            for i, (key, start, end) in enumerate(found):
                if i == 0:
                    left = 0
                elif found[i - 1][0] == "date" and key == "description":
                    # Date values (e.g. "05 Oct 2026") are wider than the 4-char word "Date"
                    left = start
                elif found[i - 1][0] == "description" and key in {"debit", "credit", "amount"}:
                    # Narration fills most of the gap before numeric columns
                    left = max(found[i - 1][2] + 2, start - 6)
                else:
                    left = max(0, (found[i - 1][2] + start) // 2)

                if i == len(found) - 1:
                    right = 9999
                elif key == "date" and found[i + 1][0] == "description":
                    right = found[i + 1][1]
                elif key == "description" and found[i + 1][0] in {"debit", "credit", "amount"}:
                    right = max(end + 2, found[i + 1][1] - 6)
                else:
                    right = (end + found[i + 1][1]) // 2
                spans[key] = (left, right)
            return idx, spans
    return None


def _extract_bank_summary(full_text: str) -> dict:
    sent = None
    recv = None
    for line in full_text.splitlines():
        low = line.lower()
        if not re.search(r"\btotal\b", low):
            continue
        m_d = re.search(rf"(?:total\s+(?:debits?|withdrawals?|dr))[\s:₹Rs\.]*({NUM_GROUP_OR_PLAIN})", line, re.IGNORECASE)
        if m_d and sent is None:
            sent = to_decimal(m_d.group(1), default=None)
        m_c = re.search(rf"(?:total\s+(?:credits?|deposits?|cr))[\s:₹Rs\.]*({NUM_GROUP_OR_PLAIN})", line, re.IGNORECASE)
        if m_c and recv is None:
            recv = to_decimal(m_c.group(1), default=None)
    if sent is None and recv is None:
        return {}
    return {"reported_total_debit": sent, "reported_total_credit": recv, "note": None, "has_self_transfer_exclusion": False}


def _extract_amount_from_cell(cell_text: str) -> Tuple[Optional[Decimal], Optional[str]]:
    """Return (signed_decimal_or_none, cr_dr_indicator) from a single column cell."""
    s = (cell_text or "").strip()
    if not s or s in {"-", "--", "nil", "NIL", "N/A", "0", "0.00"}:
        return None, None
    m = AMOUNT_DECIMAL_RE.search(s) or AMOUNT_WITH_SYMBOL_RE.search(s)
    if not m:
        # Whole number inside an explicit Debit/Credit/Amount column
        m_int = re.fullmatch(rf"([(\-+]?)\s*(?:₹|Rs\.?|INR)?\s*({NUM_GROUP_OR_PLAIN})\s*([)]?)\s*(CR|DR|Cr|Dr)?\.?", s, re.IGNORECASE)
        if not m_int:
            return None, None
        val = to_decimal(m_int.group(2), default=None)
        if val is None or val == 0:
            return None, None
        neg = (m_int.group(1) in {"-", "("}) or (m_int.group(3) == ")")
        if neg:
            val = -val
        ind = (m_int.group(4) or "").upper() or None
        return val, ind

    val = to_decimal(m.group("num"), default=None)
    if val is None or val == 0:
        return None, None
    is_paren = bool(m.groupdict().get("paren_open") and m.groupdict().get("paren_close"))
    sign = m.groupdict().get("sign") or ""
    if is_paren or sign == "-":
        val = -val
    ind = (m.groupdict().get("dir") or "").upper() or None
    return val, ind


def _parse_bank_table_layout(layout_pages: List[str], plain_pages: List[str]) -> Tuple[List[dict], List[str], dict]:
    """Column-position-aware parser for standard Indian bank statement PDFs."""
    summary_info = _extract_bank_summary("\n".join(plain_pages))
    all_lines: List[str] = []
    for p in layout_pages:
        for ln in p.splitlines():
            if ln.strip():
                all_lines.append(ln.rstrip())

    header_info = _find_bank_header_spans(all_lines)
    if not header_info:
        return [], [], summary_info

    header_idx, spans = header_info
    columns_detected = [k.title() for k in spans.keys()]
    has_dc_cols = "debit" in spans or "credit" in spans

    # Group rows anchored by a valid date in the date column span
    raw_entries: List[Tuple[date, Dict[str, List[str]]]] = []
    curr_date: Optional[date] = None
    curr_cells: Dict[str, List[str]] = {}

    for line in all_lines[header_idx + 1:]:
        stripped = re.sub(r"\s+", " ", line).strip()
        if not stripped or NOISE_LINE_RE.match(stripped):
            continue
        # Stop at obvious statement summary / total rows
        if re.match(r"^(?:total|grand\s+total|closing\s+balance|statement\s+summary)\b", stripped, re.IGNORECASE):
            continue
        # Skip repeated table headers on subsequent pages
        if re.search(r"\bdate\b", stripped, re.IGNORECASE) and re.search(
            r"\b(?:narration|particulars|description)\b", stripped, re.IGNORECASE
        ) and re.search(r"\b(?:debit|withdrawal|credit|deposit|amount|balance)\b", stripped, re.IGNORECASE):
            continue

        d_start, d_end = spans["date"]
        # Read date starting at d_start with enough room so wide date formats (e.g. "05 Oct 2026")
        # are never truncated even when the header word is just "Date".
        desc_col = spans.get("description")
        wide_end = max(d_end, d_start + 16)
        if desc_col and desc_col[0] > d_start:
            wide_end = max(d_end, min(desc_col[0] + 4, d_start + 16))
        date_cell = line[d_start:wide_end].strip() if d_start < len(line) else ""
        m_d = DATE_TOKEN_RE.match(date_cell)
        parsed_d = parse_flexible_date(m_d.group("date")) if m_d else None

        if parsed_d and 1990 <= parsed_d.year <= 2100:
            if curr_date is not None:
                raw_entries.append((curr_date, curr_cells))
            curr_date = parsed_d
            curr_cells = {k: [] for k in spans}
            date_token_end = d_start + (m_d.end("date") if m_d else 0)
            for col_key, (cs, ce) in spans.items():
                eff_cs = max(cs, date_token_end) if col_key == "description" and cs <= date_token_end else cs
                slice_txt = line[eff_cs:ce].strip() if eff_cs < len(line) else ""
                if slice_txt:
                    curr_cells[col_key].append(slice_txt)
        elif curr_date is not None:
            # Multi-line wrapped narration continuation (avoid picking up footer junk)
            if "description" in spans:
                ds, de = spans["description"]
                cont = line[ds:de].strip() if ds < len(line) else ""
                if cont and not re.match(r"^\d+\s*(?:/|of)\s*\d+$", cont):
                    curr_cells["description"].append(cont)

    if curr_date is not None:
        raw_entries.append((curr_date, curr_cells))

    parsed_rows: List[dict] = []
    for idx, (tx_date, cells) in enumerate(raw_entries):
        desc = re.sub(r"\s+", " ", " ".join(cells.get("description", []))).strip()
        debit_txt = " ".join(cells.get("debit", [])).strip()
        credit_txt = " ".join(cells.get("credit", [])).strip()
        amt_txt = " ".join(cells.get("amount", [])).strip()
        type_txt = " ".join(cells.get("type", [])).strip().upper()

        amount: Optional[Decimal] = None
        tx_type: Optional[str] = None
        direction_ambiguous = False
        review_reasons: List[str] = []
        error = None

        if has_dc_cols:
            d_val, _ = _extract_amount_from_cell(debit_txt)
            c_val, _ = _extract_amount_from_cell(credit_txt)
            if d_val is not None and c_val is None:
                amount = abs(d_val)
                tx_type = "expense"
            elif c_val is not None and d_val is None:
                amount = abs(c_val)
                tx_type = "income"
            elif d_val is not None and c_val is not None:
                # Rare edge case: both populated — flag for review
                amount = abs(d_val)
                tx_type = "expense"
                direction_ambiguous = True
                review_reasons.append("Both debit and credit columns contain values — please verify amount and type.")
        elif amt_txt:
            a_val, ind = _extract_amount_from_cell(amt_txt)
            if a_val is not None:
                amount = abs(a_val)
                if type_txt in {"CR", "CREDIT", "C", "DEP", "DEPOSIT"} or ind == "CR":
                    tx_type = "income"
                elif type_txt in {"DR", "DEBIT", "D", "WD", "WITHDRAWAL"} or ind == "DR":
                    tx_type = "expense"
                elif a_val < 0:
                    tx_type = "expense"
                else:
                    direction_ambiguous = True
                    tx_type = "expense"
                    review_reasons.append("Amount has no Cr/Dr indicator or sign — please confirm income vs expense.")

        if amount is None or amount <= 0:
            error = "Missing or zero transaction amount (running balance ignored)"

        # Extract optional UPI / Bank reference ID
        ref_id = None
        ref_type = None
        m_upi = UPI_TXN_ID_RE.search(desc)
        if m_upi:
            ref_id = m_upi.group(1)
            ref_type = "upi"
        else:
            m_ref = BANK_REF_ID_RE.search(desc)
            if m_ref:
                ref_id = m_ref.group(1)
                ref_type = "bank_ref"

        # Clean merchant hint
        merchant = None
        if desc:
            parts = [p.strip() for p in re.split(r"[/|]", desc) if p.strip()]
            if desc.upper().startswith("UPI") and len(parts) >= 3:
                for p in parts[1:]:
                    if not p.isdigit() and len(p) >= 3 and "@" not in p and p.upper() not in {"DR", "CR", "PAY", "UPI"}:
                        merchant = p[:120]
                        break
            if not merchant:
                merchant = re.sub(r"\b\d{6,}\b", "", desc).strip(" -:/")[:120] or desc[:120]

        parsed_rows.append({
            "row_index": idx,
            "transaction_date": tx_date,
            "transaction_time": None,
            "title": (merchant or desc or "Bank Transaction")[:180],
            "merchant": merchant,
            "description": desc or merchant or "Bank Transaction",
            "amount": amount,
            "transaction_type": tx_type or "expense",
            "reference_id": ref_id,
            "reference_type": ref_type,
            "account_info": None,
            "payment_method": "UPI" if "upi" in desc.lower() else "Bank Transfer",
            "is_valid": error is None,
            "error": error,
            "direction_ambiguous": direction_ambiguous,
            "review_reasons": review_reasons,
        })

    return parsed_rows, columns_detected, summary_info


def _parse_generic_pdf_lines(plain_pages: List[str]) -> List[dict]:
    """Conservative line-based fallback for simple text bank PDFs without detected column headers.

    Guards against picking up running balance as the transaction amount when 2 amounts exist.
    """
    full_text = "\n".join(plain_pages)
    pattern = re.compile(
        r"^(?P<date>\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}|\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}|\d{1,2}\s+[A-Za-z]{3},?\s+\d{2,4})"
        r"\s+(?P<desc>.+?)\s+"
        r"(?P<amt>[-+]?(?:₹|Rs\.?|INR)?\s*[\d,]+\.\d{2})\s*(?P<dir>CR|DR|Cr|Dr)?"
        r"(?:\s+[-+]?(?:₹|Rs\.?|INR)?\s*[\d,]+\.\d{2}\s*(?:CR|DR|Cr|Dr)?)?$"
    )
    rows: List[dict] = []
    for idx, line in enumerate(full_text.splitlines()):
        clean = re.sub(r"\s+", " ", line).strip()
        if not clean or NOISE_LINE_RE.match(clean):
            continue
        if re.match(r"^(?:total|opening|closing|summary)\b", clean, re.IGNORECASE):
            continue
        m = pattern.match(clean)
        if not m:
            continue
        tx_date = parse_flexible_date(m.group("date"))
        if not tx_date:
            continue
        raw_amt = m.group("amt")
        signed = to_decimal(raw_amt, default=None)
        if signed is None or signed == 0:
            continue
        direction = (m.group("dir") or "").upper()
        review_reasons = []
        direction_ambiguous = False
        if direction == "CR":
            tx_type = "income"
        elif direction == "DR":
            tx_type = "expense"
        elif signed < 0:
            tx_type = "expense"
        else:
            tx_type = "expense"
            direction_ambiguous = True
            review_reasons.append("No explicit Cr/Dr indicator — please confirm income vs expense.")

        desc = m.group("desc").strip()
        m_ref = BANK_REF_ID_RE.search(desc)
        rows.append({
            "row_index": len(rows),
            "transaction_date": tx_date,
            "transaction_time": None,
            "title": desc[:180],
            "merchant": re.sub(r"\b\d{6,}\b", "", desc).strip(" -:/")[:120] or desc[:120],
            "description": desc,
            "amount": abs(signed),
            "transaction_type": tx_type,
            "reference_id": m_ref.group(1) if m_ref else None,
            "reference_type": "bank_ref" if m_ref else None,
            "account_info": None,
            "payment_method": "UPI" if "upi" in desc.lower() else "Bank Transfer",
            "is_valid": True,
            "error": None,
            "direction_ambiguous": direction_ambiguous,
            "review_reasons": review_reasons,
        })
    return rows


# ---------------------------------------------------------------------------
# Public Entrypoint for PDF Extraction
# ---------------------------------------------------------------------------

def extract_pdf_statement(file_path: Path) -> dict:
    """Layered PDF extraction entrypoint returning normalized rows, format metadata & reconciliation."""
    extracted = _extract_pdf_pages(file_path)
    if extracted["status"] != "ok":
        return {
            "statement_format": "unknown_pdf",
            "extraction_method": "ocr_required" if extracted["status"] == "ocr_required" else extracted["status"],
            "extraction_status": extracted["status"],
            "page_count": extracted["page_count"],
            "scanned_pages": extracted["scanned_pages"],
            "ocr_used": extracted["ocr_used"],
            "ocr_available": extracted["ocr_available"],
            "columns": [],
            "column_mapping": {},
            "rows": [],
            "summary_totals": {},
            "warning": extracted["error"],
        }

    plain_pages = extracted["plain_pages"]
    layout_pages = extracted["layout_pages"]
    full_plain = "\n".join(plain_pages)
    warnings: List[str] = []

    if extracted["scanned_pages"]:
        pg_list = ", ".join(str(p + 1) for p in extracted["scanned_pages"][:5])
        if extracted["ocr_available"]:
            warnings.append(f"Some pages ({pg_list}) still had little readable text after OCR. Please verify completeness.")
        else:
            warnings.append(
                f"Mixed PDF detected: page(s) {pg_list} appear scanned/image-based and could not be read because OCR is not installed on this server."
            )

    # 1. Dedicated Google Pay parser
    if _is_google_pay_statement(full_plain):
        rows, summary_totals = _parse_gpay_blocks(layout_pages, plain_pages)
        if rows:
            return {
                "statement_format": "google_pay_pdf",
                "extraction_method": "gpay_block_ocr" if extracted["ocr_used"] else "gpay_block_layout",
                "extraction_status": "partial" if extracted["scanned_pages"] else "success",
                "page_count": extracted["page_count"],
                "scanned_pages": extracted["scanned_pages"],
                "ocr_used": extracted["ocr_used"],
                "ocr_available": extracted["ocr_available"],
                "columns": ["Date", "Time", "Description", "UPI Transaction ID", "Amount", "Type"],
                "column_mapping": {},
                "rows": rows,
                "summary_totals": summary_totals,
                "warning": " ".join(warnings) if warnings else None,
            }
        warnings.append(
            "This looks like a Google Pay statement, but no individual transaction blocks could be parsed automatically. "
            "Please check whether the PDF uses a different layout or export a CSV/XLSX bank statement."
        )
        return {
            "statement_format": "google_pay_pdf",
            "extraction_method": "gpay_block_layout",
            "extraction_status": "unsupported_format",
            "page_count": extracted["page_count"],
            "scanned_pages": extracted["scanned_pages"],
            "ocr_used": extracted["ocr_used"],
            "ocr_available": extracted["ocr_available"],
            "columns": [],
            "column_mapping": {},
            "rows": [],
            "summary_totals": summary_totals,
            "warning": " ".join(warnings),
        }

    # 2. General column-aware bank statement PDF parser
    table_rows, cols_detected, summary_totals = _parse_bank_table_layout(layout_pages, plain_pages)
    if table_rows:
        return {
            "statement_format": "bank_statement_pdf",
            "extraction_method": "bank_layout_ocr" if extracted["ocr_used"] else "bank_layout_table",
            "extraction_status": "partial" if extracted["scanned_pages"] else "success",
            "page_count": extracted["page_count"],
            "scanned_pages": extracted["scanned_pages"],
            "ocr_used": extracted["ocr_used"],
            "ocr_available": extracted["ocr_available"],
            "columns": cols_detected,
            "column_mapping": {},
            "rows": table_rows,
            "summary_totals": summary_totals,
            "warning": " ".join(warnings) if warnings else None,
        }

    # 3. Conservative line-based fallback
    line_rows = _parse_generic_pdf_lines(plain_pages)
    if line_rows:
        warnings.append("Parsed using generic PDF line matching. Please carefully verify dates, amounts, and transaction types before importing.")
        return {
            "statement_format": "generic_pdf",
            "extraction_method": "pypdf_text_lines",
            "extraction_status": "partial",
            "page_count": extracted["page_count"],
            "scanned_pages": extracted["scanned_pages"],
            "ocr_used": extracted["ocr_used"],
            "ocr_available": extracted["ocr_available"],
            "columns": ["Date", "Description", "Amount", "Type"],
            "column_mapping": {},
            "rows": line_rows,
            "summary_totals": summary_totals,
            "warning": " ".join(warnings),
        }

    # 4. Honest unsupported-format response
    warnings.append(
        "Readable text was found in this PDF, but the statement format was not recognized automatically. "
        "Try uploading your original Google Pay PDF, or export your bank statement as CSV or XLSX for accurate column mapping."
    )
    return {
        "statement_format": "unsupported_pdf",
        "extraction_method": "pypdf_text",
        "extraction_status": "unsupported_format",
        "page_count": extracted["page_count"],
        "scanned_pages": extracted["scanned_pages"],
        "ocr_used": extracted["ocr_used"],
        "ocr_available": extracted["ocr_available"],
        "columns": [],
        "column_mapping": {},
        "rows": [],
        "summary_totals": summary_totals,
        "warning": " ".join(warnings),
    }
