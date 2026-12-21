"""Cash-Flow Forecasting Engine (7 / 30 / 90 days).

Uses Pandas, NumPy, and Scikit-learn (LinearRegression when sufficient history exists).
Falls back transparently to moving-average / profile-baseline estimates when data is limited.
Never presents forecasts as guaranteed future balances.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List
from uuid import UUID

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models.finance import Transaction
from app.models.intelligence import Forecast
from app.models.recurring import Subscription
from app.models.user import UserProfile
from app.services.recurring_service import advance_due_date, monthly_equivalent
from app.utils.money import safe_float_for_chart, to_decimal


def _compute_baseline_rates(txs: List[Transaction], profile: UserProfile) -> Dict:
    today = date.today()
    if not txs:
        monthly_inc = to_decimal(profile.monthly_income)
        commitments = sum(
            (to_decimal(v) for v in (profile.commitments_json or {}).values()),
            Decimal("0.00"),
        )
        return {
            "method": "profile_baseline_estimate",
            "confidence": "low",
            "daily_income": monthly_inc / Decimal("30"),
            "daily_expense": commitments / Decimal("30"),
            "history_days": 0,
            "tx_count": 0,
            "expense_std": Decimal("0.00"),
            "warnings": [
                "Insufficient transaction history. Forecast uses your onboarding income and monthly commitments as a transparent baseline estimate."
            ],
        }

    records = [
        {
            "date": t.transaction_date,
            "income": float(to_decimal(t.amount)) if t.transaction_type == "income" else 0.0,
            "expense": float(to_decimal(t.amount)) if t.transaction_type == "expense" else 0.0,
        }
        for t in txs
    ]
    df = pd.DataFrame(records)
    daily = df.groupby("date", as_index=False)[["income", "expense"]].sum()
    min_date = daily["date"].min()
    span_days = max(1, (today - min_date).days + 1)

    warnings = []
    if span_days < 21 or len(txs) < 10:
        avg_daily_inc = max(
            float(daily["income"].sum()) / max(span_days, 30),
            float(to_decimal(profile.monthly_income)) / 30.0,
        )
        avg_daily_exp = float(daily["expense"].sum()) / max(span_days, 1)
        warnings.append(
            f"Limited history ({len(txs)} transactions over {span_days} days). Forecast uses a simple moving average estimate."
        )
        return {
            "method": "moving_average_baseline",
            "confidence": "low",
            "daily_income": to_decimal(avg_daily_inc),
            "daily_expense": to_decimal(avg_daily_exp),
            "history_days": span_days,
            "tx_count": len(txs),
            "expense_std": to_decimal(float(daily["expense"].std() or 0.0)),
            "warnings": warnings,
        }

    # Reindex to full daily series to capture zero-spend days accurately
    full_range = pd.date_range(start=min_date, end=today, freq="D")
    daily["date"] = pd.to_datetime(daily["date"])
    daily_full = daily.set_index("date").reindex(full_range, fill_value=0.0).reset_index()
    daily_full.columns = ["date", "income", "expense"]

    # Linear regression on weekly aggregated expenses for stability
    if span_days >= 42:
        weekly = daily_full.set_index("date").resample("W")[["income", "expense"]].sum().reset_index()
        X = np.arange(len(weekly)).reshape(-1, 1)
        y_exp = weekly["expense"].values
        model = LinearRegression()
        model.fit(X, y_exp)
        next_weekly_pred = float(model.predict([[len(weekly)]])[0])
        hist_weekly_avg = float(np.mean(y_exp[-8:]))
        # Blend regression with recent average to prevent wild extrapolation
        blended_weekly_exp = max(0.0, 0.45 * next_weekly_pred + 0.55 * hist_weekly_avg)
        daily_exp = blended_weekly_exp / 7.0
        daily_inc = max(
            float(weekly["income"].tail(8).mean()) / 7.0,
            float(to_decimal(profile.monthly_income)) / 30.0 if to_decimal(profile.monthly_income) > 0 else 0.0,
        )
        method = "linear_regression_blended"
        confidence = "medium" if span_days < 90 else "high"
    else:
        recent_days = min(len(daily_full), 30)
        daily_exp = float(daily_full["expense"].tail(recent_days).mean())
        daily_inc = max(
            float(daily_full["income"].tail(recent_days).mean()),
            float(to_decimal(profile.monthly_income)) / 30.0 if to_decimal(profile.monthly_income) > 0 else 0.0,
        )
        method = "moving_average_30d"
        confidence = "medium"
        warnings.append("Using 30-day moving average. Add 60+ days of history to unlock trend regression.")

    exp_std = float(daily_full["expense"].std() or 0.0)
    return {
        "method": method,
        "confidence": confidence,
        "daily_income": to_decimal(daily_inc),
        "daily_expense": to_decimal(daily_exp),
        "history_days": span_days,
        "tx_count": len(txs),
        "expense_std": to_decimal(exp_std),
        "warnings": warnings,
    }


def generate_cashflow_forecast(db: Session, user_id: UUID, horizon_days: int = 30) -> dict:
    horizon_days = horizon_days if horizon_days in (7, 30, 90) else 30
    today = date.today()
    cutoff = today - timedelta(days=180)

    profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    if not profile:
        profile = UserProfile(user_id=user_id)

    txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.transaction_date >= cutoff)
        .order_by(Transaction.transaction_date.asc())
        .all()
    )

    subs = (
        db.query(Subscription)
        .filter(Subscription.user_id == user_id, Subscription.status == "active")
        .all()
    )

    rates = _compute_baseline_rates(txs, profile)
    starting_balance = to_decimal(profile.current_balance)

    # Map upcoming recurring charges day-by-day over horizon
    sub_events: Dict[date, Decimal] = {}
    end_date = today + timedelta(days=horizon_days)
    for s in subs:
        due = s.next_due_date
        guard = 0
        while due <= end_date and guard < 20:
            if due > today:
                sub_events[due] = sub_events.get(due, Decimal("0.00")) + to_decimal(s.amount)
            due = advance_due_date(due, s.frequency)
            guard += 1

    # Subtract average monthly recurring cost from variable daily expense to avoid double counting
    total_monthly_subs = sum((monthly_equivalent(s.amount, s.frequency) for s in subs), Decimal("0.00"))
    var_daily_exp = max(Decimal("0.00"), rates["daily_expense"] - (total_monthly_subs / Decimal("30")))

    expected_income_day = profile.expected_income_day or 1
    monthly_income_baseline = to_decimal(profile.monthly_income)

    running_bal = starting_balance
    total_proj_income = Decimal("0.00")
    total_proj_expense = Decimal("0.00")
    shortage_dates = []
    series = []
    warnings = list(rates["warnings"])

    uncertainty_daily = rates["expense_std"] * Decimal("0.35")

    for day_offset in range(1, horizon_days + 1):
        d = today + timedelta(days=day_offset)
        # Apply discrete income on expected income day when monthly income is known; else smooth daily
        if monthly_income_baseline > 0:
            day_inc = monthly_income_baseline if d.day == min(expected_income_day, 28) else Decimal("0.00")
        else:
            day_inc = rates["daily_income"]

        sub_due_amt = sub_events.get(d, Decimal("0.00"))
        day_exp = var_daily_exp + sub_due_amt

        running_bal = running_bal + day_inc - day_exp
        total_proj_income += day_inc
        total_proj_expense += day_exp

        if running_bal < 0:
            shortage_dates.append(d.isoformat())

        spread = uncertainty_daily * Decimal(str(np.sqrt(day_offset)))
        series.append({
            "date": d.isoformat(),
            "projected_balance": safe_float_for_chart(running_bal),
            "upper_bound": safe_float_for_chart(running_bal + spread),
            "lower_bound": safe_float_for_chart(running_bal - spread),
            "projected_income": safe_float_for_chart(day_inc),
            "projected_expense": safe_float_for_chart(day_exp),
            "scheduled_payments": safe_float_for_chart(sub_due_amt),
        })

    if shortage_dates:
        warnings.append(
            f"Potential cash shortage detected starting {shortage_dates[0]}. Review upcoming commitments or discretionary spending."
        )

    projected_savings = total_proj_income - total_proj_expense
    upcoming_pressure = sum(sub_events.values(), Decimal("0.00"))

    # Persist snapshot for history/audit
    snapshot = Forecast(
        user_id=user_id,
        horizon_days=horizon_days,
        method=rates["method"],
        confidence_level=rates["confidence"],
        starting_balance=starting_balance,
        projected_income=to_decimal(total_proj_income),
        projected_expenses=to_decimal(total_proj_expense),
        projected_balance=to_decimal(running_bal),
        projected_savings=to_decimal(projected_savings),
        series_json=series if horizon_days <= 30 else series[::3],
        warnings_json=warnings,
        generated_at=utcnow(),
    )
    db.add(snapshot)
    db.commit()

    return {
        "horizon_days": horizon_days,
        "method": rates["method"],
        "confidence_level": rates["confidence"],
        "history_days": rates["history_days"],
        "transactions_analyzed": rates["tx_count"],
        "starting_balance": safe_float_for_chart(starting_balance),
        "projected_income": safe_float_for_chart(total_proj_income),
        "projected_expenses": safe_float_for_chart(total_proj_expense),
        "projected_balance": safe_float_for_chart(running_bal),
        "projected_savings": safe_float_for_chart(projected_savings),
        "upcoming_payment_pressure": safe_float_for_chart(upcoming_pressure),
        "shortage_dates": shortage_dates[:5],
        "warnings": warnings,
        "series": series,
        "disclaimer": "Estimates are based on historical patterns, configured income, and recurring payments. Future balances are not guaranteed.",
    }
