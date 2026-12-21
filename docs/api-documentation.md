# API Documentation

Interactive OpenAPI/Swagger documentation is served automatically at `/docs` (and `/redoc`) when the FastAPI backend is running.

## Endpoint Groups

### System
- `GET /api/health` — Database and integration readiness check.

### Authentication (`/api/auth`)
- `POST /api/auth/register` — Register account & generate 6-digit hashed OTP.
- `POST /api/auth/verify-otp` — Verify single-use OTP, activate account, issue tokens.
- `POST /api/auth/resend-otp` — Rate-limited OTP resend with cooldown.
- `POST /api/auth/login` — Authenticate and issue JWT access + refresh tokens.
- `POST /api/auth/refresh` — Rotate refresh token (with family revocation on reuse).
- `POST /api/auth/logout` — Revoke refresh token.
- `POST /api/auth/logout-all` — Revoke all active user sessions.
- `GET /api/auth/sessions` — List active sessions.
- `POST /api/auth/forgot-password` — Generate single-use expiring reset link.
- `POST /api/auth/reset-password` — Reset password & revoke active sessions.
- `POST /api/auth/change-password` — Update password for authenticated user.
- `GET /api/auth/me` — Fetch authenticated user, profile, and preferences.

### Users, Onboarding & Privacy (`/api/users`)
- `POST /api/users/onboarding`
- `PUT /api/users/profile`
- `GET /api/users/preferences` · `PUT /api/users/preferences`
- `GET /api/users/accounts` · `POST /api/users/accounts`
- `GET /api/users/privacy/export` — Download full personal JSON archive.
- `GET /api/users/privacy/audit-logs`
- `DELETE /api/users/privacy/account`

### Transactions & Categories
- `GET /api/categories` · `POST /api/categories`
- `GET /api/categorization/rules` · `POST /api/categorization/rules` · `DELETE /api/categorization/rules/{id}`
- `GET /api/categorization/status`
- `GET /api/transactions` · `POST /api/transactions` · `GET /api/transactions/{id}` · `PUT /api/transactions/{id}` · `DELETE /api/transactions/{id}`

### Statement Imports (`/api/imports`)
- `POST /api/imports/upload` — Upload CSV/XLSX/PDF and return initial preview.
- `POST /api/imports/preview` — Re-parse uploaded statement with custom column mapping.
- `POST /api/imports/confirm` — Commit selected non-duplicate transactions (or cancel).
- `GET /api/imports/history`
- `GET /api/imports/statements` · `DELETE /api/imports/statements/{id}`

### Planning & Recurring
- `GET /api/budgets` · `POST /api/budgets` · `PUT /api/budgets/{id}` · `DELETE /api/budgets/{id}`
- `GET /api/goals` · `POST /api/goals` · `PUT /api/goals/{id}` · `DELETE /api/goals/{id}`
- `GET /api/subscriptions` · `POST /api/subscriptions` · `PUT /api/subscriptions/{id}` · `DELETE /api/subscriptions/{id}` · `GET /api/subscriptions/detect`
- `GET /api/scheduled-payments` · `POST /api/scheduled-payments/{id}/action`

### Intelligence, AI, Reports & Notifications
- `GET /api/dashboard/summary` · `GET /api/dashboard/charts` · `GET /api/dashboard/insights`
- `GET /api/forecast?horizon_days=7|30|90`
- `GET /api/safe-to-spend`
- `GET /api/financial-health`
- `POST /api/simulation`
- `GET /api/ai/status` · `GET /api/ai/sessions` · `GET /api/ai/history` · `POST /api/ai/chat` · `DELETE /api/ai/sessions/{id}`
- `GET /api/reports/monthly` · `GET /api/reports/export/csv` · `GET /api/reports/export/pdf`
- `GET /api/notifications` · `POST /api/notifications/{id}/read` · `POST /api/notifications/read-all` · `DELETE /api/notifications/{id}`
- `GET /api/connected-accounts/status`
