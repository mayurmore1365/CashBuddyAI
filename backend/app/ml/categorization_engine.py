"""4-Layer Hybrid Transaction Categorization Engine.

Layer 1: User-specific rules (highest precedence, learned from corrections or manually defined)
Layer 2: Deterministic merchant & keyword matching
Layer 3: Scikit-learn TF-IDF + Logistic Regression trained on user's labeled transactions
         (only activates when sufficient training data exists — never pretends to be trained!)
Layer 4: Confidence score & review band (high / medium / low)
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from uuid import UUID

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sqlalchemy.orm import Session

from app.models.finance import CategorizationRule, Transaction, TransactionCategory
from app.services.category_service import get_category_by_name_map, get_user_categories
from app.utils.defaults import MERCHANT_KEYWORDS

MIN_ML_SAMPLES = 15
MIN_ML_CLASSES = 2


@dataclass
class CategorizationResult:
    category_id: Optional[UUID]
    category_name: Optional[str]
    confidence: Decimal
    confidence_band: str  # high | medium | low
    source: str  # rule | keyword | ml | fallback
    needs_review: bool


def _band_for_confidence(conf: float) -> Tuple[str, bool]:
    if conf >= 0.80:
        return "high", False
    if conf >= 0.55:
        return "medium", True
    return "low", True


class HybridCategorizer:
    def __init__(self, db: Session, user_id: UUID):
        self.db = db
        self.user_id = user_id
        self.categories: List[TransactionCategory] = get_user_categories(db, user_id)
        self.cat_by_id: Dict[UUID, TransactionCategory] = {c.id: c for c in self.categories}
        self.cat_by_name_type: Dict[Tuple[str, str], TransactionCategory] = {
            (c.name.lower(), c.type): c for c in self.categories
        }
        self.rules: List[CategorizationRule] = (
            db.query(CategorizationRule)
            .filter(CategorizationRule.user_id == user_id, CategorizationRule.is_active.is_(True))
            .order_by(CategorizationRule.priority.asc(), CategorizationRule.times_applied.desc())
            .all()
        )
        self._ml_models: Dict[str, Optional[Pipeline]] = {}
        self._ml_status: Dict[str, dict] = {}
        self._train_ml_models()

    def _train_ml_models(self) -> None:
        """Train per-type TF-IDF + LogisticRegression only when sufficient labeled data exists."""
        for tx_type in ("expense", "income"):
            rows = (
                self.db.query(Transaction)
                .filter(
                    Transaction.user_id == self.user_id,
                    Transaction.transaction_type == tx_type,
                    Transaction.category_id.isnot(None),
                    Transaction.needs_review.is_(False),
                )
                .limit(2000)
                .all()
            )
            texts = []
            labels = []
            for r in rows:
                txt = " ".join(filter(None, [r.title, r.merchant, r.description])).strip().lower()
                if txt and r.category_id in self.cat_by_id:
                    texts.append(txt)
                    labels.append(str(r.category_id))

            unique_labels = set(labels)
            if len(texts) >= MIN_ML_SAMPLES and len(unique_labels) >= MIN_ML_CLASSES:
                try:
                    pipe = Pipeline([
                        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=1500)),
                        ("clf", LogisticRegression(max_iter=500, C=1.5)),
                    ])
                    pipe.fit(texts, labels)
                    self._ml_models[tx_type] = pipe
                    self._ml_status[tx_type] = {
                        "trained": True,
                        "sample_count": len(texts),
                        "class_count": len(unique_labels),
                        "min_samples_required": MIN_ML_SAMPLES,
                    }
                except Exception:
                    self._ml_models[tx_type] = None
                    self._ml_status[tx_type] = {
                        "trained": False,
                        "sample_count": len(texts),
                        "class_count": len(unique_labels),
                        "min_samples_required": MIN_ML_SAMPLES,
                    }
            else:
                self._ml_models[tx_type] = None
                self._ml_status[tx_type] = {
                    "trained": False,
                    "sample_count": len(texts),
                    "class_count": len(unique_labels),
                    "min_samples_required": MIN_ML_SAMPLES,
                }

    @property
    def ml_status(self) -> dict:
        return self._ml_status

    def categorize(
        self,
        title: str = "",
        description: str = "",
        merchant: Optional[str] = None,
        tx_type: str = "expense",
    ) -> CategorizationResult:
        combined = " ".join(filter(None, [title, merchant or "", description])).strip().lower()
        merchant_l = (merchant or "").strip().lower()
        desc_l = (description or "").strip().lower()
        title_l = (title or "").strip().lower()

        # Layer 1: User-specific categorization rules
        for rule in self.rules:
            if rule.transaction_type and rule.transaction_type != tx_type:
                continue
            kw = rule.keyword.strip().lower()
            if not kw:
                continue
            haystack = {
                "merchant": merchant_l,
                "description": desc_l,
                "title": title_l,
            }.get(rule.match_field, combined)
            if kw in haystack and rule.category_id in self.cat_by_id:
                cat = self.cat_by_id[rule.category_id]
                if cat.type == tx_type:
                    conf = 0.95
                    band, needs_review = _band_for_confidence(conf)
                    return CategorizationResult(cat.id, cat.name, Decimal(f"{conf:.4f}"), band, "rule", needs_review)

        # Layer 2: Merchant keyword matching
        for cat_name, keywords in MERCHANT_KEYWORDS.items():
            cat = self.cat_by_name_type.get((cat_name.lower(), tx_type))
            if not cat:
                continue
            for kw in keywords:
                if kw in combined:
                    # Slightly higher confidence for exact merchant-like matches
                    conf = 0.88 if len(kw) >= 4 else 0.78
                    band, needs_review = _band_for_confidence(conf)
                    return CategorizationResult(cat.id, cat.name, Decimal(f"{conf:.4f}"), band, "keyword", needs_review)

        # Layer 3: Scikit-learn ML classification (only when trained)
        model = self._ml_models.get(tx_type)
        if model is not None and combined:
            try:
                probs = model.predict_proba([combined])[0]
                best_idx = int(np.argmax(probs))
                best_prob = float(probs[best_idx])
                best_cat_id = UUID(str(model.classes_[best_idx]))
                cat = self.cat_by_id.get(best_cat_id)
                if cat and best_prob >= 0.35:
                    band, needs_review = _band_for_confidence(best_prob)
                    return CategorizationResult(
                        cat.id, cat.name, Decimal(f"{best_prob:.4f}"), band, "ml", needs_review
                    )
            except Exception:
                pass

        # Layer 4: Safe fallback -> route to review inbox
        fallback_name = "Other Expenses" if tx_type == "expense" else "Other Income"
        fallback = self.cat_by_name_type.get((fallback_name.lower(), tx_type))
        return CategorizationResult(
            fallback.id if fallback else None,
            fallback.name if fallback else None,
            Decimal("0.2000"),
            "low",
            "fallback",
            True,
        )


def learn_from_override(
    db: Session,
    user_id: UUID,
    category_id: UUID,
    tx_type: str,
    merchant: Optional[str] = None,
    title: str = "",
) -> Optional[CategorizationRule]:
    """Store an explicit user-approved categorization rule (never mandatory for peer transfers)."""
    raw_kw = (merchant or title or "").strip()
    if len(raw_kw) < 3:
        return None
    # Keep first meaningful token/phrase up to 40 chars
    kw = raw_kw.lower()[:40]
    existing = (
        db.query(CategorizationRule)
        .filter(
            CategorizationRule.user_id == user_id,
            CategorizationRule.keyword == kw,
            CategorizationRule.category_id == category_id,
        )
        .first()
    )
    if existing:
        existing.times_applied += 1
        existing.is_active = True
        return existing

    rule = CategorizationRule(
        user_id=user_id,
        category_id=category_id,
        keyword=kw,
        match_field="merchant" if merchant else "any",
        transaction_type=tx_type,
        priority=50,
        times_applied=1,
        is_active=True,
    )
    db.add(rule)
    return rule
