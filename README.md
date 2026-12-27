# Smart Inventory Management System

A multi-tenant, full-stack B2B SaaS Inventory Management System featuring role-based access control (RBAC), workspace onboarding with email verification and team invitations, complete purchase-to-sales-to-invoice workflows, audit-trailed stock movements, payment integration (Razorpay), analytics, and demand forecasting powered by CatBoost and classical time-series baselines.

---

## Live Demo

- **Backend API (Render):** [https://smart-inventory-management-system-d4n7.onrender.com](https://smart-inventory-management-system-d4n7.onrender.com)
- **Health Check:** [https://smart-inventory-management-system-d4n7.onrender.com/api/v1/health](https://smart-inventory-management-system-d4n7.onrender.com/api/v1/health)
- **Frontend SPA:** Hosted on Vercel (configure `VITE_API_URL` to point to the backend API URL above)

> *Note: On production deployments, interactive API docs (`/docs`, `/openapi.json`) and test cleanup routes are disabled by default for security.*

---

## Key Features

- **Multi-Tenant SaaS Workspaces & Auth Lifecycle**
  - Atomic workspace signup (`Organization` + `Owner` + `Membership`) with unique lowercase slugs
  - Email verification (`/verify-email`) enforced before sign-in
  - Rotating DB-backed refresh tokens with family reuse detection, short-lived JWT access tokens, `/logout`, and `/logout-all`
  - Forgot password / reset password (`/forgot-password`, `/reset-password`) and authenticated password change
  - Team invitations (`/accept-invite`) with role pinning and revocation
  - Soft-deactivation, last-owner/admin protection, account lockout, sliding-window rate limiting, and secret-redacted `audit_logs`
  - Transactional email delivery via **Gmail API (OAuth2)** with SMTP fallback and gated local dev-link preview
- **Role-Based Access Control (RBAC)**
  - Hierarchical roles: `owner`, `admin`, `manager`, `staff`, `user`, `viewer`
  - Strict tenant isolation (`organization_id`) across all 20 domain tables, routes, and services
  - Read-only `viewer` blocked from mutating stock, orders, customers, returns, invoices, and payments
- **Core Inventory & ERP Workflows**
  - Products (composite per-tenant SKU & barcode uniqueness, reorder levels), Categories, Suppliers, and Customers
  - Purchase Orders & Purchase Returns with receiving workflow
  - Sales Orders (packing, shipping, stock deduction) & Sales Returns
  - Invoices (auto-generated per-tenant numbering), Payments (Razorpay order creation & hardened HMAC/capture/currency/replay verification)
  - Immutable `InventoryLog` stock movement audit trail and real-time low-stock notifications
  - Global search (wildcard-escaped), Dashboard KPIs, JSON & formula-safe CSV Reports
- **Demand Forecasting**
  - Classical baselines (`Naive-1`, `Seasonal Naive-7`, `SMA-7`, `SMA-28`) and causal **CatBoost V3** model
  - Readily inspectable walk-forward evaluation metrics and honest baseline comparison notices in the UI
- **Modern Responsive UI**
  - Split-screen dark/cream SaaS auth flows (`/login`, `/signup`, `/verify-email`, `/forgot-password`, `/reset-password`, `/accept-invite`)
  - Accessible forms (WCAG AA contrast, password visibility toggles, live strength checklist, `role="alert"` banners)
  - Responsive mobile sidebar drawer, user profile menu with org/role badges, invite-based `SettingsPage`

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, Vite, Tailwind CSS, React Router, Axios, Lucide Icons, Recharts, Vitest, Testing Library, ESLint |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, Uvicorn, Alembic, python-jose, bcrypt/passlib |
| **Database** | PostgreSQL (Neon in production) with connection pooling (`pool_pre_ping`, `pool_recycle`, TCP keepalives); SQLite for isolated unit tests |
| **Email & Payments** | Gmail API (OAuth2 refresh-token flow, stdlib HTTP), optional SMTP, Razorpay |
| **ML & Forecasting** | CatBoost, scikit-learn, pandas, NumPy, Jupyter Notebooks |
| **Testing** | pytest, FastAPI `TestClient`, Vitest, Playwright (E2E) |
| **Deployment** | Render (Backend API), Vercel (Frontend SPA), Neon (PostgreSQL) |

---

## System Architecture

```mermaid
flowchart LR
    SPA["React SPA (Vercel)\nAuthContext + Single-Flight Refresh"] -->|"HTTPS + Bearer JWT"| API["FastAPI API (Render)\nSecurity Headers + CORS + Rate Limit"]
    API --> Auth["Auth & RBAC Layer\nget_current_membership -> org_id"]
    Auth --> Services["Domain Services (Tenant-Scoped)\nOrders, Invoices, Payments, Forecast"]
    Services --> DB["PostgreSQL (Neon)\n28 Tables + Composite Unique Constraints"]
    Services --> Gmail["Gmail API (OAuth2)\nVerify / Reset / Invite Emails"]
    Services --> RZP["Razorpay API\nOrder & Signature Verification"]
    Services --> ML["ml/src/predictor.py\nCatBoost V3 + SMA-28 Baseline"]
```

### Repository Structure

```text
smart-inventory-management-system/
├── backend/
│   ├── alembic/              # Database migration chain (head: f1a2b3c4d5e6)
│   ├── app/
│   │   ├── auth/             # JWT, bcrypt, RBAC, dependencies, rate limiter
│   │   ├── database/         # SQLAlchemy engine & resilient session pooling
│   │   ├── models/           # 28 SQLAlchemy models (multi-tenant SaaS schema)
│   │   ├── routes/           # FastAPI REST routers (auth, domain, forecast, health)
│   │   ├── schemas/          # Pydantic v2 validation schemas
│   │   └── services/         # Tenant-scoped business logic, Gmail API, audit log
│   ├── scripts/              # One-off local helper scripts (generate_gmail_token.py)
│   ├── tests/                # pytest suite (auth, RBAC, IDOR, ERP, ML parity, email)
│   ├── .env.example
│   ├── alembic.ini
│   ├── init_db.py            # Role seeding & default org helper (imported by lifespan)
│   └── requirements.txt
├── frontend/
│   ├── public/               # Static icons & SPA _redirects
│   ├── src/
│   │   ├── api/              # Axios client with cross-tab single-flight refresh
│   │   ├── components/       # Auth shell, layout, notifications, forecasting widgets
│   │   ├── context/          # AuthContext session management
│   │   ├── pages/            # Auth, ERP, forecasting, reports & settings pages
│   │   ├── tests/            # Vitest unit & component tests
│   │   └── utils/            # Auth, validation, redirect & error helpers
│   ├── .env.example
│   ├── package.json
│   └── vercel.json
├── docs/
│   └── DESIGN.md             # Editorial UI design system guidelines
├── ml/
│   ├── data/                 # Retail demand forecasting dataset
│   ├── models/               # Active CatBoost models, metadata & evaluation CSVs
│   ├── notebooks/            # 10 EDA, feature engineering & validation notebooks
│   ├── src/                  # predictor.py, feature_pipeline.py, validation runner
│   └── requirements.txt
├── tests/
│   └── e2e/                  # Playwright end-to-end specs
├── playwright.config.ts
├── package.json              # Root devDependencies for Playwright
└── vercel.json
```

---

## Database Design

The schema comprises **28 tables** managed by Alembic (head revision `f1a2b3c4d5e6`):

- **Multi-Tenant & Security Core (6 new tables):**
  `organizations`, `memberships` (unique `(user_id, organization_id)`), `invitations`, `one_time_tokens` (`verify_email` / `reset_password`), `refresh_tokens` (family-tracked rotation), `audit_logs`.
- **Hardened Identity & Access:**
  `users` (case-insensitive unique indexes on `LOWER(email)` and `LOWER(username)`, `is_active NOT NULL`, `token_version`, `email_verified_at`, `failed_login_attempts`, `locked_until`, `password_changed_at`, `deleted_at`), `roles`.
- **20 Tenant-Scoped Domain Tables:**
  `categories`, `suppliers`, `customers`, `products`, `purchases`, `purchase_items`, `purchase_returns`, `purchase_return_items`, `sales_orders`, `sales_order_items`, `sales_returns`, `sales_return_items`, `invoices`, `invoice_items`, `payments`, `packages`, `shipments`, `inventory_logs`, `notifications`, `system_settings`.
- **Composite Per-Tenant Constraints:**
  Unique constraints are scoped per workspace (e.g., `(organization_id, sku)`, `(organization_id, barcode)`, `(organization_id, name)` for categories, `(organization_id, po_number)`, `(organization_id, invoice_number)`, and composite PK `(organization_id, key)` on `system_settings`).

---

## Machine Learning Methodology & Evaluation

Demand forecasting code and artifacts live under `ml/`:

1. **Data & Pipelines:** Historical retail demand dataset (`ml/data/retail_store_inventory.csv`), reproducible causal lag/rolling feature pipeline (`ml/src/feature_pipeline.py`), and 10 structured notebooks (`ml/notebooks/`).
2. **Leakage Discovery & V3 Remediation:** An earlier experimental model (V2) showed artificially inflated accuracy due to target leakage (`Demand_Change_1` derived from current-day `Units Sold`). It was flagged as leaky and replaced with a **strictly causal 5-fold walk-forward V3 evaluation** (`ml/models/walk_forward_v3_metrics.csv`).
3. **Actual Leakage-Free Walk-Forward V3 Results:**

| Model | MAE | RMSE | WAPE (%) | R² |
| --- | ---: | ---: | ---: | ---: |
| Naive-1 | 120.28 | 154.20 | 87.94% | -1.05 |
| Seasonal Naive-7 | 118.31 | 151.72 | 86.50% | -0.98 |
| SMA-7 | 93.53 | 115.01 | 68.38% | -0.14 |
| **SMA-28 (Default Production Baseline)** | **89.84** | **109.68** | **65.68%** | **-0.04** |
| **CatBoost V3 (Causal, Experimental)** | **89.32** | **108.22** | **65.30%** | **-0.01** |

*Engineering conclusion:* Because CatBoost V3 offers only marginal improvement over `SMA-28` on the benchmark dataset, **`SMA-28` is used as the default production baseline** while CatBoost V3 remains selectable for experimentation.

---

## Local Installation & Setup

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- PostgreSQL (local or Neon)

### 1. Backend
```bash
cd backend
python -m venv venv
# Windows (Git Bash): source venv/Scripts/activate
# macOS/Linux:        source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit backend/.env with your local PostgreSQL URL and JWT_SECRET_KEY.
# For local dev without Gmail API credentials, set:
#   ENV=development
#   ALLOW_DEV_AUTH_LINKS=true

alembic upgrade head
uvicorn app.main:app --reload
```
Backend runs at `http://127.0.0.1:8000` (health: `/api/v1/health`).

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env
# Set VITE_API_URL=http://127.0.0.1:8000/api/v1 (or rely on Vite proxy)
npm run dev
```
Frontend runs at `http://localhost:5173`.

---

## Environment Configuration

See [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example) for full templates. Key backend variables:

| Variable | Description |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string (`sslmode=require` on Neon) |
| `ENV` | `production` (default, fail-closed) or `development` / `test` |
| `JWT_SECRET_KEY` | Random secret, **32+ characters required in production** |
| `ALGORITHM` | `HS256` (allowlisted) |
| `FRONTEND_URL` | Deployed SPA origin (used to build email action links) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`, `EMAIL_FROM` | Gmail API OAuth2 credentials for transactional emails |
| `TRUST_PROXY_HEADERS` | `true` on Render behind a reverse proxy; `false` otherwise |
| `AUTO_INIT_DB` | Set `false` in production once Alembic migrations are applied |
| `ALLOW_DEV_AUTH_LINKS` | Keep `false` in production; `true` locally to preview links in UI |
| `ENABLE_TEST_ROUTES`, `ENABLE_API_DOCS` | Keep `false` in production |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Optional Razorpay payment integration |

*Helper script:* To generate a Gmail OAuth2 refresh token locally, place Google OAuth `credentials.json` in `backend/` and run `python backend/scripts/generate_gmail_token.py`. Both `credentials.json` and `gmail_token.json` are gitignored.

---

## Testing

```bash
# Backend tests (auth, RBAC, multi-tenant IDOR, ERP, Gmail API, ML parity)
cd backend
pytest tests/ -v

# Frontend unit & component tests
cd frontend
npx vitest run

# Frontend lint & production build
cd frontend
npm run lint
npm run build

# End-to-end Playwright tests (requires backend & frontend running)
npm install
npx playwright test
```

---

## Deployment

- **Database (Neon PostgreSQL):** Create a database branch/backup, then run `cd backend && alembic upgrade head` against your Neon URL before switching the app to `AUTO_INIT_DB=false`.
- **Backend (Render):** Root Directory is **`backend/`** with the **native Python runtime** and start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Render clones the full repository at `/opt/render/project/src/`, so `backend/app/services/forecast_service.py` still resolves `../ml/src` cleanly. Because Root Directory is `backend/`, commits that modify **only `ml/`** will not auto-trigger a Render redeploy — configure **Build Filters** to include `ml/**` or trigger a **manual redeploy** after ML-only updates. Configure all production environment variables listed above.
- **Frontend (Vercel):** Set Root Directory to `frontend/`, set `VITE_API_URL=https://<your-render-backend>/api/v1`, and deploy. SPA rewrites for all auth and app routes are preconfigured in `vercel.json` and `frontend/vercel.json`.

---

## Known Limitations

- Rate limiting is currently in-memory per process; multi-worker horizontal scaling should move rate limits to Redis or an API gateway.
- Short-lived access tokens and refresh tokens are currently stored in `localStorage` to simplify decoupled cross-origin deployments (Render + Vercel); migrating refresh tokens to `HttpOnly; Secure; SameSite` cookies with CSRF protection is recommended for same-site deployments.
- CatBoost V3 demand forecasting performs comparably to `SMA-28` on the synthetic retail benchmark; richer domain-specific historical sales data is needed for significant ML gains.
- Gmail OAuth consent screens left in Google *Testing* mode expire refresh tokens after 7 days; publish the OAuth app to *In Production* for long-lived production tokens.
- Some older Pydantic schemas still emit V2 class-based `Config` deprecation warnings (non-blocking).

---

## Author

**Paras Ravishankar Geed**
