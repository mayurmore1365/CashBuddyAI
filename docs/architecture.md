# CashBuddy AI — Architecture Overview

## High-Level System Architecture

```text
React + Vite + Tailwind Frontend (Vercel)
        │  HTTPS / REST + Bearer JWT (auto refresh rotation)
        ▼
FastAPI Backend (Render)
  ├── API Routers (auth, users, transactions, imports, planning, intelligence)
  ├── Security Layer (Argon2id, JWT, opaque refresh tokens, rate limiter, audit logs)
  ├── Statement Processing Engine (Pandas, OpenPyXL, pypdf + OCR detection path)
  ├── Hybrid Categorization Engine (User Rules → Merchant Keywords → Scikit-learn TF-IDF/LR)
  ├── Cash-Flow Forecasting Engine (Pandas/NumPy/LinearRegression + baseline fallback)
  ├── Financial Intelligence Engine (Dashboard, Safe-to-Spend, Health Score, What-If)
  ├── Reporting Engine (CSV + ReportLab PDF)
  └── Grounded AI Assistant (Gemini / OpenAI-compatible API + deterministic fallback)
        │
        ▼
Managed PostgreSQL Database (SQLAlchemy 2.0 + Alembic migrations)
```

## Key Design Decisions

1. **Decimal-Safe Monetary Integrity:** All balances, transactions, budgets, goals, and subscriptions are persisted as `NUMERIC(14, 2)` and computed using Python `Decimal`. Conversion to `float` happens solely at the chart JSON serialization boundary.
2. **Double-Counting Prevention:**
   - Savings goal contributions are tracked independently of the bank transaction ledger.
   - Scheduled recurring payments are distinct from confirmed actual transactions and automatically matched when corresponding bank imports arrive.
   - Safe-to-Spend deduplicates upcoming subscriptions against remaining essential budgets.
3. **Safe AI Grounding:** The LLM never executes SQL or accesses raw statements/secrets. All metrics are calculated deterministically by `build_grounded_context()` for the authenticated user ID only.
4. **Honest Fallbacks:** When email credentials, Gemini API keys, OCR engines, or sufficient ML training samples are absent, CashBuddy clearly reports status in the API and UI rather than faking results.
5. **Future Account Aggregator Readiness:** Manual entry, CSV, XLSX, and PDF imports feed the same normalized `Transaction` ingestion and categorization pipeline so regulated Indian Account Aggregator connectors can plug in later.
