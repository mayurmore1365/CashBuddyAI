# CashBuddy AI 💸

### Track Better. Spend Smarter. Save More.

**An AI-powered Personal Financial Health & Cash-Flow Copilot.**

CashBuddy AI helps individuals understand their spending habits, manage their money, plan savings, and make smarter financial decisions through intelligent financial tracking and AI-powered insights.

🌐 **Live Application:** https://cashbuddy-ai.vercel.app

---

## 🚀 Overview

Managing personal finances shouldn't require complicated spreadsheets or multiple applications.

CashBuddy AI brings essential financial management tools together in one platform, helping users understand:

- **Where is my money going?** Track income, expenses, transactions and spending categories.
- **Where will my money go next?** Monitor recurring payments, budgets and projected cash flow.
- **How can I save more?** Set savings goals, monitor financial health and receive intelligent financial insights.

The platform combines financial data analysis, automated categorization, forecasting and an AI-powered assistant to provide a unified personal finance experience.

## ✨ Key Features

### 1. Personal Finance Dashboard
- Overview of current balance, income and expenses.
- Monthly savings and cash-flow summaries.
- Financial Health Score.
- Visual spending analytics and transaction history.

### 2. Transaction Management
- Add, edit and delete transactions.
- Categorize income and expenses.
- Search and filter financial records.
- Import financial statements.
- Automatic transaction categorization.

### 3. Smart Budgeting & Savings
- Create monthly budgets.
- Set personalized savings goals.
- Monitor budget utilization.
- Track savings progress.

### 4. Cash-Flow Intelligence
- Cash-flow forecasting.
- Safe-to-Spend estimation.
- Recurring payment detection.
- Subscription monitoring.
- Financial trend analysis.

### 5. AI Financial Assistant
- Ask questions about personal finances.
- Get spending insights and financial explanations.
- Receive personalized savings recommendations.
- Explore financial scenarios using what-if analysis.
- Get answers grounded in available financial data.

### 6. Reports & Data Management
- Import CSV and Excel statements.
- Generate financial reports.
- Export financial information.
- Manage account settings and preferences.

### 7. Authentication & Security
- Email and password registration.
- Secure login and session management.
- Argon2id password hashing.
- JWT authentication and refresh-token rotation.
- Secure password recovery.
- User-level data isolation.

---

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS |
| Routing | React Router |
| API Communication | Axios |
| Data Visualization | Recharts |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL, SQLAlchemy |
| Migrations | Alembic |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn |
| AI Integration | Google Gemini API |
| Authentication | JWT, Argon2id |
| Reports | ReportLab, CSV |
| Frontend Deployment | Vercel |
| Backend Deployment | Render |
| Database Hosting | Neon PostgreSQL |

---

## 🏗️ System Architecture

```text
                 USER
                   |
                   v
          React + Vite Frontend
                 (Vercel)
                   |
                   | REST API
                   v
           FastAPI Backend
                 (Render)
                   |
          +--------+---------+
          |        |         |
          v        v         v
       Neon DB   AI Engine  ML Engine
       PostgreSQL Gemini   Scikit-learn
          |        |         |
          +--------+---------+
                   |
                   v
          Financial Insights
          Reports & Forecasts
                   |
                   v
                  USER
```

---

## 📂 Project Structure

```text
CashBuddyAI/
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── layouts/
│   │   ├── pages/
│   │   ├── services/
│   │   └── utils/
│   ├── package.json
│   └── vite.config.js
│
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── core/
│   │   ├── ml/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── utils/
│   ├── migrations/
│   ├── tests/
│   └── requirements.txt
│
├── docs/
├── docker-compose.yml
├── render.yaml
└── README.md
```

---

## ⚙️ Local Installation & Setup

### Prerequisites

Install the following:

- Python 3.12+
- Node.js 20+
- npm
- PostgreSQL (or a compatible local SQLite setup)

### 1. Clone the Repository

```bash
git clone https://github.com/mayurmore1365/CashBuddyAI.git
cd CashBuddyAI
```

### 2. Backend Setup

```bash
cd backend

python -m venv .venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create your local environment file:

```bash
copy .env.example .env
```

On macOS/Linux:

```bash
cp .env.example .env
```

Configure the required database connection and a strong secret key in `backend/.env`.

For a local SQLite development setup, use an appropriate SQLite database URL supported by the project configuration.

Start the backend:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend API:

http://127.0.0.1:8000

Swagger API documentation:

http://127.0.0.1:8000/docs

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open:

http://localhost:5173

Configure the frontend API base URL using the appropriate environment variable documented in `frontend/.env.example`.

### 4. Run Backend Tests

From the backend directory:

```bash
pytest -v tests/test_cashbuddy.py
```

---

## 🔑 Environment Variables

Keep credentials and API keys on the backend. Never commit real secrets to GitHub.

Common backend configuration includes:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Database connection |
| `SECRET_KEY` | JWT and application security |
| `GEMINI_API_KEY` | Gemini AI integration |
| `AI_PROVIDER` | AI provider selection |
| `EMAIL_PROVIDER` | Email service selection |
| `RESEND_API_KEY` | Resend email integration |
| `ALLOW_DEV_RESET_PREVIEW` | Development-only password-reset preview setting |

Use the supplied `.env.example` files as the source of truth for all required settings.

**Important:** Email delivery depends on the selected provider's sender verification and recipient restrictions. A configured email API does not guarantee delivery to every recipient.

---

## 🔐 Security

CashBuddy AI incorporates several security practices:

- Argon2id password hashing.
- JWT-based authentication.
- Refresh-token rotation and reuse detection.
- Secure password-reset tokens.
- Rate limiting on authentication endpoints.
- User-level authorization and financial data isolation.
- Private handling of uploaded financial statements.
- Environment-based secret management.
- Audit logging.

Passwords and API credentials should never be stored in source code or committed to the repository.

---

## ☁️ Deployment Architecture

The production application uses separate hosting services:

| Component | Platform |
|---|---|
| Frontend | Vercel |
| Backend API | Render |
| PostgreSQL Database | Neon |
| AI Service | Google Gemini API |
| Email Service | Resend |

**Production Links**

- Application: https://cashbuddy-ai.vercel.app
- Backend Health: https://cashbuddy-backend-uxqb.onrender.com/api/health
- Backend API Docs: https://cashbuddy-backend-uxqb.onrender.com/docs

---

## 🔮 Future Scope

Potential future improvements include:

- Account Aggregator ecosystem integration.
- More advanced conversational financial coaching.
- Enhanced predictive financial analytics.
- Improved transaction intelligence.
- Automated financial goal recommendations.
- More personalized financial planning.

---

## 🎯 Problem Statement

**FT-05: AI-Based Personal Financial Health & Cash-Flow Copilot**

CashBuddy AI aims to make personal financial management more accessible, understandable and intelligent by combining financial tracking, predictive analytics and AI-powered assistance in a single platform.

---

## 👨‍💻 Project

**CashBuddy AI — Track Better. Spend Smarter. Save More.**

GitHub Repository: https://github.com/mayurmore1365/CashBuddyAI

Live Application: https://cashbuddy-ai.vercel.app

