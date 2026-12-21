"""AI Financial Assistant with strict backend data grounding.

Safety guarantees:
1. All numbers are calculated by the backend financial query engine strictly for the authenticated user.
2. The LLM never executes SQL, never modifies records, and never sees secrets/OTPs/tokens/raw statements.
3. Supports Gemini API or OpenAI-compatible endpoints via env vars.
4. Gracefully falls back to a transparent, deterministic data-grounded response when API keys are unconfigured.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
import json
import re
from typing import Dict, List, Optional, Tuple
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml.forecasting_engine import generate_cashflow_forecast
from app.models.finance import Budget, Transaction
from app.models.recurring import Subscription
from app.services.financial_intelligence import (
    _month_bounds,
    _prev_month,
    calculate_financial_health_score,
    calculate_safe_to_spend,
    get_dashboard_summary,
    get_period_totals,
)
from app.services.recurring_service import annual_equivalent, monthly_equivalent
from app.utils.money import format_inr, safe_float_for_chart, to_decimal


def build_grounded_context(db: Session, user_id: UUID, question: str) -> dict:
    """Backend financial query engine: calculates exact sanitized metrics for the authenticated user only."""
    today = date.today()
    m_start, m_end = _month_bounds(today.year, today.month)
    py, pm = _prev_month(today.year, today.month)
    pm_start, pm_end = _month_bounds(py, pm)

    summary = get_dashboard_summary(db, user_id)
    prev_totals = get_period_totals(db, user_id, pm_start, pm_end)

    # Category totals (current & previous month)
    curr_txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= m_start,
            Transaction.transaction_date <= m_end,
        )
        .all()
    )
    cat_totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for t in curr_txs:
        cat_totals[t.category.name if t.category else "Uncategorized"] += to_decimal(t.amount)
    top_categories = [
        {"category": k, "amount_inr": safe_float_for_chart(v)}
        for k, v in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)[:8]
    ]

    # Active subscriptions
    subs = db.query(Subscription).filter(Subscription.user_id == user_id, Subscription.status == "active").all()
    sub_list = [
        {
            "name": s.name,
            "amount_inr": safe_float_for_chart(s.amount),
            "frequency": s.frequency,
            "monthly_equivalent_inr": safe_float_for_chart(monthly_equivalent(s.amount, s.frequency)),
            "annual_equivalent_inr": safe_float_for_chart(annual_equivalent(s.amount, s.frequency)),
            "next_due_date": s.next_due_date.isoformat(),
        }
        for s in sorted(subs, key=lambda x: monthly_equivalent(x.amount, x.frequency), reverse=True)[:10]
    ]
    total_monthly_subs = sum((monthly_equivalent(s.amount, s.frequency) for s in subs), Decimal("0.00"))

    safe_info = calculate_safe_to_spend(db, user_id)
    health = calculate_financial_health_score(db, user_id, persist=False)
    forecast_30 = generate_cashflow_forecast(db, user_id, horizon_days=30)

    # Active budgets
    budgets = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == today.month, Budget.year == today.year).all()
    budget_summary = []
    for b in budgets:
        cname = b.category.name if b.category else "Category"
        spent = cat_totals.get(cname, Decimal("0.00"))
        util = (spent / b.amount * Decimal("100")) if b.amount > 0 else Decimal("0")
        budget_summary.append({
            "category": cname,
            "budget_inr": safe_float_for_chart(b.amount),
            "spent_inr": safe_float_for_chart(spent),
            "utilization_pct": safe_float_for_chart(util),
        })

    # Optional purchase affordability extraction (e.g., "Can I afford a ₹20,000 purchase?")
    purchase_check = None
    amt_match = re.search(r"₹\s*([\d,]+(?:\.\d+)?)|\b([\d,]{3,})(?:\s*(?:rs|inr|rupees))?\b", question.lower())
    if any(w in question.lower() for w in ("afford", "buy", "purchase")) and amt_match:
        raw_num = amt_match.group(1) or amt_match.group(2)
        if raw_num:
            try:
                purchase_amt = to_decimal(raw_num, default=None)
                if purchase_amt and purchase_amt > 0:
                    sts = to_decimal(safe_info["safe_to_spend"])
                    bal = to_decimal(summary["current_balance"])
                    purchase_check = {
                        "purchase_amount_inr": safe_float_for_chart(purchase_amt),
                        "fits_safe_to_spend": purchase_amt <= sts,
                        "shortfall_vs_safe_to_spend_inr": safe_float_for_chart(max(Decimal("0"), purchase_amt - sts)),
                        "balance_after_purchase_inr": safe_float_for_chart(bal - purchase_amt),
                    }
            except ValueError:
                pass

    return {
        "as_of_date": today.isoformat(),
        "currency": "INR",
        "summary": {
            "current_balance_inr": summary["current_balance"],
            "monthly_income_inr": summary["monthly_income"],
            "monthly_expenses_inr": summary["monthly_expenses"],
            "monthly_savings_inr": summary["monthly_savings"],
            "savings_rate_pct": summary["savings_rate"],
            "savings_target_inr": summary["savings_target"],
            "previous_month_expenses_inr": safe_float_for_chart(prev_totals["expenses"]),
            "expense_change_vs_last_month_pct": summary["expense_change_pct"],
            "transaction_count": summary["transaction_count"],
        },
        "top_expense_categories_this_month": top_categories,
        "budgets": budget_summary,
        "active_subscriptions": sub_list,
        "total_monthly_subscriptions_inr": safe_float_for_chart(total_monthly_subs),
        "safe_to_spend": {
            "safe_to_spend_inr": safe_info["safe_to_spend"],
            "suggested_daily_limit_inr": safe_info["suggested_daily_limit"],
            "total_reserved_inr": safe_info["total_reserved"],
            "days_remaining": safe_info["days_remaining_in_month"],
        },
        "financial_health": {
            "score": health["overall_score"],
            "band": health["band"],
            "has_sufficient_data": health["has_sufficient_data"],
        },
        "forecast_30d": {
            "projected_balance_inr": forecast_30["projected_balance"],
            "projected_income_inr": forecast_30["projected_income"],
            "projected_expenses_inr": forecast_30["projected_expenses"],
            "confidence": forecast_30["confidence_level"],
            "method": forecast_30["method"],
        },
        "purchase_affordability_check": purchase_check,
    }


def _build_deterministic_reply(question: str, ctx: dict) -> str:
    """Accurate, zero-hallucination fallback grounded strictly in calculated backend metrics."""
    q = question.lower()
    s = ctx["summary"]
    top = ctx["top_expense_categories_this_month"]
    sts = ctx["safe_to_spend"]
    fh = ctx["financial_health"]
    fc = ctx["forecast_30d"]
    subs = ctx["active_subscriptions"]

    bal = format_inr(to_decimal(s["current_balance_inr"]))
    inc = format_inr(to_decimal(s["monthly_income_inr"]))
    exp = format_inr(to_decimal(s["monthly_expenses_inr"]))
    sav = format_inr(to_decimal(s["monthly_savings_inr"]))

    if s["transaction_count"] == 0 and s["current_balance_inr"] == 0:
        return (
            "I don't see any transactions or balance recorded yet. "
            "Add your income/expenses manually or import a bank statement (CSV, XLSX, or text PDF) so I can analyze your finances accurately."
        )

    if ctx.get("purchase_affordability_check"):
        pc = ctx["purchase_affordability_check"]
        amt = format_inr(to_decimal(pc["purchase_amount_inr"]))
        safe_str = format_inr(to_decimal(sts["safe_to_spend_inr"]))
        after_bal = format_inr(to_decimal(pc["balance_after_purchase_inr"]))
        if pc["fits_safe_to_spend"]:
            return (
                f"Based on your recorded figures, a **{amt}** purchase fits within your current estimated Safe-to-Spend amount of **{safe_str}**.\n\n"
                f"- Current balance: **{bal}**\n"
                f"- Estimated balance after purchase: **{after_bal}**\n\n"
                "_Note: This is an estimate based on your tracked bills, budgets, and savings target — not financial advice._"
            )
        gap = format_inr(to_decimal(pc["shortfall_vs_safe_to_spend_inr"]))
        return (
            f"A **{amt}** purchase exceeds your current estimated Safe-to-Spend of **{safe_str}** by **{gap}**.\n\n"
            f"- Current balance: **{bal}** (would drop to **{after_bal}**)\n"
            f"- Reserved for upcoming bills, essential budgets, and savings target: **{format_inr(to_decimal(sts['total_reserved_inr']))}**\n\n"
            "You can test saving for this over a few months in the **What-If Simulator**."
        )

    # Check if user asked about a specific category
    for item in top:
        if item["category"].lower() in q:
            return (
                f"So far this month, you have spent **{format_inr(to_decimal(item['amount_inr']))}** on **{item['category']}**.\n\n"
                f"Your total monthly expenses are **{exp}**, with net savings of **{sav}** ({s['savings_rate_pct']:.1f}% savings rate)."
            )

    if any(w in q for w in ("subscription", "recurring")):
        if not subs:
            return "You don't have any active subscriptions recorded yet. Add them in the **Subscriptions** section or run auto-detection on your transaction history."
        lines = [f"- **{x['name']}**: {format_inr(to_decimal(x['amount_inr']))} ({x['frequency']}, ~{format_inr(to_decimal(x['monthly_equivalent_inr']))}/mo, next due {x['next_due_date']})" for x in subs[:5]]
        return (
            f"Your active subscriptions cost roughly **{format_inr(to_decimal(ctx['total_monthly_subscriptions_inr']))}/month**.\n\n"
            "Top recurring charges:\n" + "\n".join(lines)
        )

    if any(w in q for w in ("compare", "last month", "previous")):
        prev_exp = format_inr(to_decimal(s["previous_month_expenses_inr"]))
        chg = s["expense_change_vs_last_month_pct"]
        chg_text = f" ({chg:+.1f}% change)" if chg is not None else " (no previous month baseline yet)"
        return (
            f"**This month vs. last month:**\n\n"
            f"- This month expenses: **{exp}**\n"
            f"- Last month expenses: **{prev_exp}**{chg_text}\n"
            f"- This month income: **{inc}**\n"
            f"- Current net savings: **{sav}** ({s['savings_rate_pct']:.1f}%)"
        )

    if any(w in q for w in ("safe", "limit", "daily")):
        return (
            f"Your estimated **Safe-to-Spend** is **{format_inr(to_decimal(sts['safe_to_spend_inr']))}** "
            f"(suggested daily limit: **{format_inr(to_decimal(sts['suggested_daily_limit_inr']))}/day** over {sts['days_remaining']} remaining days).\n\n"
            f"- Current balance: **{bal}**\n"
            f"- Reserved commitments & targets: **{format_inr(to_decimal(sts['total_reserved_inr']))}**\n\n"
            "_Estimate only; based on your recorded data._"
        )

    if any(w in q for w in ("forecast", "next month", "predict", "future", "balance")):
        return (
            f"Based on your **30-day cash-flow estimate** (method: `{fc['method']}`, confidence: **{fc['confidence']}**):\n\n"
            f"- Projected income: **{format_inr(to_decimal(fc['projected_income_inr']))}**\n"
            f"- Projected expenses: **{format_inr(to_decimal(fc['projected_expenses_inr']))}**\n"
            f"- Estimated balance in 30 days: **{format_inr(to_decimal(fc['projected_balance_inr']))}**\n\n"
            "_Estimates are not guaranteed future balances._"
        )

    if any(w in q for w in ("health", "score")):
        if not fh["has_sufficient_data"]:
            return "There isn't enough tracked data yet to compute your full Financial Health Score. Add more transactions, income details, and budgets first."
        return f"Your current **CashBuddy Financial Health Score** is **{fh['score']}/100 ({fh['band']})** — an educational wellness indicator based on your tracked savings, budgets, and cash flow."

    if any(w in q for w in ("where", "most", "top", "going", "category", "reduce", "save")):
        if top:
            top_lines = [f"- **{c['category']}**: {format_inr(to_decimal(c['amount_inr']))}" for c in top[:4]]
            return (
                f"Here is where your money is going this month (total expenses: **{exp}**):\n\n"
                + "\n".join(top_lines)
                + f"\n\nYour current savings rate is **{s['savings_rate_pct']:.1f}%** ({sav}). "
                "Focusing on the top discretionary categories above and testing reductions in the **What-If Simulator** can help increase monthly savings."
            )

    return (
        f"Here is your current financial snapshot (as of {ctx['as_of_date']}):\n\n"
        f"- **Current Balance:** {bal}\n"
        f"- **Monthly Income:** {inc}\n"
        f"- **Monthly Expenses:** {exp}\n"
        f"- **Monthly Savings:** {sav} ({s['savings_rate_pct']:.1f}%)\n"
        f"- **Estimated Safe-to-Spend:** {format_inr(to_decimal(sts['safe_to_spend_inr']))}\n"
        f"- **Recurring Costs:** {format_inr(to_decimal(ctx['total_monthly_subscriptions_inr']))}/mo"
    )


async def generate_ai_reply(
    db: Session,
    user_id: UUID,
    question: str,
    chat_history: Optional[List[dict]] = None,
) -> Tuple[str, str, dict]:
    """Return (reply_text, provider_used, grounded_facts_summary)."""
    ctx = build_grounded_context(db, user_id, question)
    system_prompt = (
        "You are CashBuddy AI, a personal financial health copilot for users in India. "
        "CRITICAL RULES:\n"
        "1. ONLY use numbers explicitly provided in the VERIFIED_USER_DATA JSON below. NEVER invent, guess, or calculate conflicting amounts.\n"
        "2. Use Indian Rupee (₹) formatting.\n"
        "3. Clearly distinguish factual recorded data from estimates (Safe-to-Spend, forecasts) and educational suggestions.\n"
        "4. Never claim to execute actions, access bank accounts, or provide licensed financial/tax/investment advice.\n"
        "5. Keep responses concise, structured with short bullet points, and encouraging.\n\n"
        f"VERIFIED_USER_DATA:\n{json.dumps(ctx, ensure_ascii=False)}"
    )

    provider = settings.AI_PROVIDER.lower().strip()

    # Option 1: Gemini API
    if provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
            contents = []
            for m in (chat_history or [])[-6:]:
                role = "user" if m["role"] == "user" else "model"
                contents.append({"role": role, "parts": [{"text": m["content"]}]})
            contents.append({"role": "user", "parts": [{"text": question}]})
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 650},
            }
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if text:
                    return text, f"gemini:{settings.GEMINI_MODEL}", ctx
        except Exception:
            pass

    # Option 2: OpenAI-compatible API
    if provider == "openai_compatible" and settings.OPENAI_COMPAT_BASE_URL and settings.OPENAI_COMPAT_API_KEY:
        try:
            url = settings.OPENAI_COMPAT_BASE_URL.rstrip("/") + "/chat/completions"
            messages = [{"role": "system", "content": system_prompt}]
            for m in (chat_history or [])[-6:]:
                messages.append({"role": m["role"], "content": m["content"]})
            messages.append({"role": "user", "content": question})
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.OPENAI_COMPAT_API_KEY}"},
                    json={"model": settings.OPENAI_COMPAT_MODEL, "messages": messages, "temperature": 0.2},
                )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                if text:
                    return text, f"openai_compatible:{settings.OPENAI_COMPAT_MODEL}", ctx
        except Exception:
            pass

    # Safe deterministic fallback (clearly labeled as local grounded engine)
    fallback_text = _build_deterministic_reply(question, ctx)
    return fallback_text, "cashbuddy_grounded_engine", ctx
