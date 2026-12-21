# Deployment Guide

## 1. Managed PostgreSQL Database
Create a PostgreSQL 16 database (Render PostgreSQL, Supabase, Neon, or Railway). Copy the connection string. CashBuddy automatically normalizes `postgres://` and `postgresql://` URLs to `postgresql+psycopg://`.

## 2. Backend Deployment (Render)
1. Push repository to GitHub/GitLab.
2. Create a **Blueprint** in Render using `render.yaml`, or create a **Web Service**:
   - **Root Directory:** `backend`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
3. Configure environment variables:
   - `ENVIRONMENT=production`
   - `ALLOW_DEV_OTP_PREVIEW=false`
   - `DATABASE_URL=<your-postgres-url>`
   - `SECRET_KEY=<64-char-random-string>`
   - `FRONTEND_URL=https://your-app.vercel.app`
   - `CORS_ORIGINS=https://your-app.vercel.app`
   - `EMAIL_PROVIDER=resend` + `RESEND_API_KEY=<key>` (or `sendgrid` + `SENDGRID_API_KEY`)
   - `EMAIL_FROM=no-reply@yourdomain.com`
   - `AI_PROVIDER=gemini` + `GEMINI_API_KEY=<key>`

## 3. Frontend Deployment (Vercel)
1. Import repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Framework preset: **Vite** (`npm run build`, output directory `dist`).
4. Set environment variable:
   - `VITE_API_BASE_URL=https://your-backend.onrender.com`
5. `vercel.json` is pre-configured for SPA client-side routing rewrites.

## 4. Docker Compose (Self-hosted / Local PostgreSQL)
```bash
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- PostgreSQL: `localhost:5432`
