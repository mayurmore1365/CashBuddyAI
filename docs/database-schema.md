# Database Schema (PostgreSQL)

All tables use UUID primary keys (native PostgreSQL `UUID` via portable `GUID` TypeDecorator), foreign keys with cascading rules, timestamps (`created_at`, `updated_at`), and `NUMERIC(14, 2)` for monetary columns.

## Normalized Tables (22)

1. `users` — Core user credentials, email verification status, onboarding flag, role.
2. `user_profiles` — Financial baseline (current balance, monthly income, frequency, income day, savings & emergency targets, commitments JSON).
3. `user_preferences` — Theme, alert toggles, low-balance threshold, essential categories, customizable health score weights.
4. `financial_accounts` — Manual/imported accounts (`bank`, `cash`, `card`, `wallet`, future `aa_future`).
5. `transaction_categories` — Global default (14 expense, 6 income) and user-defined custom categories.
6. `transactions` — Income/expense ledger with source, categorization metadata, confidence, review flag, unique `dedup_fingerprint` per user, scheduled payment link.
7. `categorization_rules` — User-specific learned/custom keyword rules.
8. `budgets` — Monthly category limits with customizable warning/critical alert thresholds.
9. `savings_goals` — Goal targets, saved amount (decoupled from ledger), target date, priority.
10. `subscriptions` — Active/paused/cancelled recurring bills with weekly/monthly/quarterly/yearly frequencies.
11. `scheduled_payments` — Upcoming expected occurrences separate from confirmed actual bank transactions.
12. `forecasts` — Stored 7/30/90-day forecast snapshots and confidence metadata.
13. `financial_health_scores` — Historical 0–100 wellness score snapshots and component breakdowns.
14. `notifications` — In-app alerts with `dedup_key` to prevent duplicate spam.
15. `uploaded_statements` — Private uploaded file metadata, SHA-256 hash, extraction method, mapping.
16. `statement_import_batches` — Import execution audit counts (imported, duplicate, failed, review).
17. `otp_verifications` — Single-use HMAC-SHA256 hashed 6-digit OTP codes with expiry & attempt tracking.
18. `password_reset_tokens` — Single-use expiring hashed reset tokens.
19. `refresh_tokens` — Rotating opaque hashed refresh tokens grouped by `family_id` for reuse detection.
20. `chat_sessions` — AI assistant conversation sessions.
21. `chat_messages` — Conversation messages with provider label and grounded fact snapshot.
22. `audit_logs` — Security and privacy audit trail.
