# CashBuddy AI

**Track Better. Spend Smarter. Save More.**

CashBuddy AI is a full-stack, AI-powered personal financial health and cash-flow copilot built for individuals in India. It helps users answer three essential questions:

1. **Where is my money going?** — Expense tracking, CSV/XLSX/PDF bank statement imports, and 4-layer hybrid categorization.
2. **Where will my money go next?** — Cash-flow forecasting (7 / 30 / 90 days), recurring payment detection, and Safe-to-Spend limits.
3. **How can I save more money?** — Smart budgets, savings goals, Financial Health Score, What-If Simulator, and a backend-grounded AI assistant.

---

## Technology Stack

- **Frontend:** React 18, Vite, Tailwind CSS, React Router v6, Axios, Recharts, Lucide React
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL (production/staging via `psycopg[binary]`, SQLite supported for isolated automated tests and local zero-dependency preview)
- **Data & ML:** Pandas, NumPy, OpenPyXL, pypdf, Scikit-learn (`TfidfVectorizer` + `LogisticRegression`, `LinearRegression`)
- **Reports:** ReportLab (PDF), CSV
- **AI Assistant:** Configurable Gemini API (`GEMINI_API_KEY`) or OpenAI-compatible API, with strict backend data grounding and a deterministic local fallback
- **Security:** Argon2id password hashing, JWT access tokens, rotating hashed refresh tokens, 6-digit single-use hashed OTP verification, rate limiting, user-level authorization, audit logs

---

## Project Structure

```text
cashbuddy-ai/
├── frontend/                  # React + Vite + Tailwind CSS (Vercel-ready)
│   ├── src/
│   │   ├── components/        # Reusable UI primitives & Logo
│   │   ├── context/           # AuthContext & ThemeContext
│   │   ├── layouts/           # Responsive AppLayout (Sidebar + Topbar)
│   │   ├── pages/             # All 23 application pages
│   │   ├── services/          # Axios client with silent JWT refresh queue
│   │   ├── utils/             # INR formatting, date helpers, error extraction
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   ├── vercel.json
│   └── .env.example
├── backend/                   # Modular FastAPI backend (Render-ready)
│   ├── app/
│   │   ├── ai/                # Grounded AI financial assistant
│   │   ├── api/routes/        # auth, users, transactions, imports, planning, intelligence
│   │   ├── core/              # config, database (GUID type), security, rate_limit, exceptions
│   │   ├── ml/                # hybrid categorization engine & cash-flow forecasting engine
│   │   ├── models/            # 22 normalized SQLAlchemy models
│   │   ├── schemas/           # Pydantic v2 request/response schemas
│   │   ├── services/          # email, audit, category, statement parser, recurring, intelligence, reports
│   │   ├── utils/             # Decimal money helpers & default categories/keywords
│   │   └── main.py
│   ├── migrations/            # Alembic migrations
│   ├── tests/                 # Pytest end-to-end test suite
│   ├── seed_demo.py           # Optional labelled demo account seed script
│   ├── requirements.txt
│   └── .env.example
├── docs/
│   ├── architecture.md
│   ├── database-schema.md
│   ├── api-documentation.md
│   └── deployment-guide.md
├── docker-compose.yml         # PostgreSQL 16 + Backend + Frontend
├── render.yaml                # Render Blueprint deployment config
└── README.md
```

---

## Quick Start (Local Development)

### 1. Prerequisites
- Python 3.12+
- Node.js 20+
- PostgreSQL 16 (or Docker Desktop to run `docker compose up postgres`)

### 2. Backend Setup

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # Windows (or: cp .env.example .env)
```

Edit `backend/.env` with your PostgreSQL `DATABASE_URL` and strong random `SECRET_KEY`.

For quick local evaluation **without** PostgreSQL installed, you may set:
```env
DATABASE_URL=sqlite:///./cashbuddy_dev.db
ALLOW_DEV_OTP_PREVIEW=true
```
> **Note:** Never enable `ALLOW_DEV_OTP_PREVIEW=true` in production.

Run migrations (PostgreSQL):
```bash
alembic revision --autogenerate -m "initial schema"
alembic upgrade head
```

Optional: seed the clearly labelled demo account (`demo@cashbuddy.ai` / `DemoPass@123`):
```bash
python seed_demo.py
```

Start the FastAPI backend:
```bash
uvicorn app.main:app --reload --port 8000
```
API Swagger docs are available at `http://127.0.0.1:8000/docs`.

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` requests automatically to `http://127.0.0.1:8000`.

### 4. Running Automated Tests

```bash
cd backend
.\.venv\Scripts\pytest.exe -v tests/test_cashbuddy.py
```

---

## External Service Configuration

External APIs are never exposed to the frontend and are cleanly configured through `backend/.env`:

| Feature | Env Variables | Behavior When Unconfigured |
| --- | --- | --- |
| **Email OTP & Reset** | `EMAIL_PROVIDER=resend` + `RESEND_API_KEY` (or `sendgrid` + `SENDGRID_API_KEY`) | Clearly reports `provider_not_configured`; does not claim email was sent |
| **AI Assistant** | `AI_PROVIDER=gemini` + `GEMINI_API_KEY` (or `openai_compatible`) | Falls back to CashBuddy's deterministic backend-grounded query engine |
| **Account Aggregator** | Future regulated integration | Clearly labeled *Coming Soon – Requires eligible regulated ecosystem participation* |

---

## Security Highlights

- Passwords hashed with **Argon2id**
- **6-digit OTPs** expire in 5 minutes, are single-use, HMAC-SHA256 hashed, rate-limited, and locked after max attempts
- **JWT access tokens** + rotating **refresh tokens** with reuse-detection family revocation
- All monetary columns use `DECIMAL/NUMERIC(14, 2)` and Python `Decimal` arithmetic
- Strict user ownership enforced on every financial query and AI tool call
- Uploaded statements stored privately outside the web root with extension, size, and magic-byte validation
- Complete JSON data export, CSV/PDF reports, session revocation, audit logs, and permanent account deletion

---

## Deployment

See [docs/deployment-guide.md](docs/deployment-guide.md) for Vercel (frontend), Render (backend), and managed PostgreSQL setup instructions.
