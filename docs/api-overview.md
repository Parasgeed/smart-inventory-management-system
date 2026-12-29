# API Reference Overview

All API endpoints are served under `/api/v1` (except root `/` and health alias `/health`).

## Authentication & Authorization

- Pass `Authorization: Bearer <access_token>` for authenticated routes.
- Interactive OpenAPI docs (`/docs`, `/redoc`, `/openapi.json`) are **disabled when `ENV=production`**. To enable locally, set `ENV=development` (or `ENABLE_API_DOCS=true`) in `backend/.env` and visit `http://127.0.0.1:8000/docs`.
- In **Demo Mode** (`is_demo=True`), authorization is **deny-by-default**: only explicitly allowlisted read-only `GET` endpoints plus `POST /forecast/demand`, `POST /forecast/backtest`, and `POST /auth/logout` are permitted. All mutations and admin endpoints return `403` with `"Create a free account to use this feature."`.

## Endpoints Summary

### Health
| Method | Route | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Database connectivity health check (`200` / `503`) |

### Authentication, Onboarding & Admin (`/api/v1/auth`)
| Method | Route | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/auth/signup` | Public (RL 5/60s) | Atomic workspace creation (`Organization` + `owner` + verification token) |
| `POST` | `/auth/login` / `/auth/login/json` | Public (RL 10/60s) | Password login issuing short-lived access JWT + rotating refresh token |
| `POST` | `/auth/demo` | Public (RL 10/60s) | One-click 30-min read-only NovaMart Retail demo JWT (requires `DEMO_ENABLED=true`) |
| `POST` | `/auth/refresh` | Public (RL 20/60s) | Single-use refresh token rotation with family reuse detection |
| `POST` | `/auth/logout` / `/auth/logout-all` | Public / Auth | Revoke current refresh token or all active sessions |
| `POST` | `/auth/verify-email` / `/auth/resend-verification` | Public | Single-use email verification (enforced before login) |
| `POST` | `/auth/forgot-password` / `/auth/reset-password` | Public | Non-enumerating password reset flow |
| `POST` | `/auth/change-password` | Auth (RL 5/60s) | Change password & rotate tokens |
| `GET` | `/auth/me` | Auth | Active user, role & organization summary |
| `POST` / `GET` / `DELETE` | `/auth/invitations` | `owner`/`admin` | Invite teammates (non-`owner`), list & revoke pending invites |
| `POST` | `/auth/invitations/accept` | Public (RL 10/60s) | Accept invitation (requires password verification for existing users) |
| `GET` / `PUT` / `DELETE` | `/auth/users` | `owner`/`admin` | Org-scoped member list, role/status update, soft-deactivation |
| `GET` | `/auth/roles` | `owner`/`admin` | List assignable roles |
| `GET` | `/auth/audit-logs` | `owner`/`admin` | Paginated org-scoped security & admin audit trail |

### Core ERP & Analytics (`/api/v1`)
| Module | Representative Routes | Auth / RBAC |
| --- | --- | --- |
| **Products** | `GET /products/`, `POST /products/`, `PUT /products/{id}`, `POST /products/{id}/adjust-stock`, `DELETE /products/{id}` | Read: Member · Write: `owner`/`admin` |
| **Categories & Suppliers** | `GET/POST/PUT/DELETE /categories/`, `/suppliers/` | Read: Member · Write: `owner`/`admin` |
| **Customers** | `GET/POST/PUT/DELETE /customers/` | Read: Member · Write: `owner`–`staff` · Delete: `owner`–`manager` |
| **Purchases & Returns** | `GET/POST /purchases/`, status/receive actions, `POST /purchase-returns/` | Read: Member · Write: `owner`–`admin` / `staff` |
| **Sales Orders & Returns** | `GET/POST /sales-orders/`, `PATCH /{id}/status`, `POST /{id}/pack`, `POST /packages/{id}/ship`, `POST /sales-returns/` | Read: Member · Write: `owner`–`staff` |
| **Invoices & Payments** | `GET/POST /invoices/`, `POST /{id}/send`, `POST /{id}/record-payment`, `POST /payments/razorpay/create-order`, `POST /payments/razorpay/verify` | Read: Member · Finance: `owner`–`manager` |
| **Dashboard & Reports** | `GET /dashboard/summary`, `/low-stock`, `/dead-stock`, `/monthly-sales`, `GET /reports/inventory`, `/sales` (JSON & formula-safe CSV) | Member |
| **Search & Notifications** | `GET /search?q=...`, `GET /notifications/`, `PUT /notifications/{id}/read`, `PUT /notifications/read-all` | Member (mark-read blocked in demo) |
| **Settings** | `GET /settings/public` (Member) · `GET/PUT /settings/` (`owner`/`admin`) | Scoped to active org |
| **Forecasting** | `POST /forecast/demand`, `POST /forecast/backtest`, `GET /forecast/readiness`, `GET /forecast/readiness/{product_id}` | Member (allowed in demo) |
