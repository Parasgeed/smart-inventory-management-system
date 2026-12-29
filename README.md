<div align="center">
  <img src="docs/assets/logo.png" alt="Smart Inventory Logo" width="76" height="76" />
  <h1>Smart Inventory Management System</h1>
  <p>
    Track stock from purchase to shipment, reconcile invoices and payments, and compare demand forecasts across products.
  </p>
  <p>
    <a href="https://smart-inventory-management-system-one.vercel.app/login">
      <img src="https://img.shields.io/badge/Live%20Demo-Explore%20NovaMart-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Live Demo" />
    </a>
    <a href="https://smart-inventory-management-system-d4n7.onrender.com/api/v1/health">
      <img src="https://img.shields.io/badge/API-FastAPI%20on%20Render-111827?style=for-the-badge&logo=fastapi&logoColor=white" alt="Backend API" />
    </a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/React-19-20232A?style=flat-square&logo=react&logoColor=61DAFB" alt="React 19" />
    <img src="https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white" alt="Vite" />
    <img src="https://img.shields.io/badge/Tailwind%20CSS-3.4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS" />
    <img src="https://img.shields.io/badge/FastAPI-Python%203.11-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/PostgreSQL-Neon-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL" />
    <img src="https://img.shields.io/badge/CatBoost-V3-FFCC00?style=flat-square" alt="CatBoost V3" />
    <img src="https://img.shields.io/badge/Playwright-E2E-2EAD33?style=flat-square&logo=playwright&logoColor=white" alt="Playwright" />
  </p>
  <p>
    <a href="#live-demo">Live Demo</a> ·
    <a href="#application-preview">Screenshots</a> ·
    <a href="#system-architecture">Architecture</a> ·
    <a href="#machine-learning-and-demand-forecasting">ML Forecasting</a> ·
    <a href="#local-installation">Setup</a> ·
    <a href="#testing-and-quality-assurance">Testing</a>
  </p>
</div>

## Live Demo

[Open the login page](https://smart-inventory-management-system-one.vercel.app/login) and select **Explore Demo**. You get 30 minutes of read-only access to **NovaMart Retail** without creating an account.

Start with a low-stock product on the dashboard. Check its stock movements, then compare its sales history with the demand forecast. The demo uses fictional records and prices in Indian rupees (₹).

The first request after inactivity may take longer while the backend starts. [Check API health](https://smart-inventory-management-system-d4n7.onrender.com/api/v1/health).

| Synthetic Demo Dataset (`backend/seed_demo.py`) | Count |
| --- | ---: |
| Categories | 8 |
| Products (incl. low-stock, out-of-stock & dead-stock) | 60 |
| Suppliers / Customers | 10 / 30 |
| Purchase Orders / Sales Orders | 165 / 593 |
| Invoices / Payments | 420 / 345 |
| Reconciled Inventory Movements | 3,636 |

## Application Preview

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="Smart Inventory Dashboard — NovaMart Retail Demo" width="100%" />

</p>

| Login & Explore Demo | Product Management |
| :---: | :---: |
| <img src="docs/screenshots/login.png" alt="Login Page with Explore Demo" /> | <img src="docs/screenshots/products.png" alt="Product Management" /> |
| **Purchase Orders** | **Sales Orders** |
| <img src="docs/screenshots/purchases.png" alt="Purchase Orders" /> | <img src="docs/screenshots/sales.png" alt="Sales Orders" /> |
| **Invoice Management** | **Demand Forecasting (CatBoost V3)** |
| <img src="docs/screenshots/invoices.png" alt="Invoice Management" /> | <img src="docs/screenshots/forecasting.png" alt="Demand Forecasting" /> |
| **Reports & Analytics** | **Organization Settings** |
| <img src="docs/screenshots/reports.png" alt="Reports and Analytics" /> | <img src="docs/screenshots/settings.png" alt="Organization Settings" /> |

## Key Features

Retail teams can follow a purchase through receipt, sale and payment in one workspace. Each organization has its own catalog, team and transaction history.

- **Inventory** — Manage products, categories, suppliers and customers. Track changes in an immutable stock ledger and receive alerts when stock reaches the reorder level.
- **Orders and payments** — Issue purchase orders, receive goods, pack and ship sales orders, generate numbered invoices, record payments and process returns. Razorpay integration includes signature, capture and replay checks.
- **Workspaces** — Invite teammates and assign owner, admin, manager, staff, user or viewer roles. Audit logs redact secrets.
- **Authentication** — Verify email addresses, reset passwords and rotate refresh tokens. Login protections include rate limits and account lockouts.
- **Reporting** — Review dashboard metrics, export JSON or CSV reports and compare experimental forecasts with moving averages.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, Vite 8, Tailwind CSS 3.4, React Router 7, Axios, `date-fns` |
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Uvicorn |
| **Database** | PostgreSQL (Neon in production; SQLite in isolated unit tests) |
| **Machine Learning** | CatBoost, scikit-learn, pandas, NumPy, Jupyter Notebooks |
| **Auth & Email** | JWT (`python-jose`), `OAuth2PasswordBearer`, `bcrypt`, Gmail API (OAuth 2.0 stdlib HTTP) |
| **Testing & Tooling** | Pytest, Vitest, Testing Library, Playwright, ESLint |
| **Deployment** | Vercel (Frontend), Render (Backend), Neon (PostgreSQL) |

## System Architecture

```mermaid
flowchart TD
    Web["React on Vercel"] -->|HTTPS| API["FastAPI on Render"]
    API --> Guard["Check membership, role and demo permissions"]
    Guard --> Services["Organization-scoped services"]
    Services --> ORM["SQLAlchemy"]
    ORM --> DB["PostgreSQL on Neon"]
    Services --> Mail["Gmail API"]
    Services --> Forecast["SMA-28 and CatBoost V3"]
    Services --> Pay["Razorpay"]
```

`backend/app/services/forecast_service.py` calls the predictor in the FastAPI process. No separate model server is required.

## Database Design

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ MEMBERSHIPS : holds
    ROLES ||--o{ MEMBERSHIPS : assigns
    ORGANIZATIONS ||--o{ PRODUCTS : owns
    CATEGORIES ||--o{ PRODUCTS : groups
    SUPPLIERS ||--o{ PRODUCTS : supplies
    ORGANIZATIONS ||--o{ PURCHASES : records
    PURCHASES ||--o{ PURCHASE_ITEMS : contains
    CUSTOMERS ||--o{ SALES_ORDERS : places
    SALES_ORDERS ||--o{ SALES_ORDER_ITEMS : contains
    SALES_ORDERS ||--o| INVOICES : bills
    INVOICES ||--o{ PAYMENTS : settles
    PRODUCTS ||--o{ INVENTORY_LOGS : tracks
```

Each of the 20 business tables has an indexed, non-null `organization_id` foreign key. Composite keys let different organizations reuse the same SKU, purchase order number or invoice number. Payment and one-time token operations use row locks. See the [database schema](docs/database-schema.md).

## Machine Learning and Demand Forecasting

**SMA-28 is the default.** It averages the previous 28 days of sales. Products with fewer than 28 consecutive days of history receive a readiness report. Users can opt into CatBoost V3 for an experimental comparison.

V2 included `Demand_Change_1`, a feature calculated using the sales value being predicted. V3 removes it and evaluates each fold using only information available before prediction.

```mermaid
flowchart TD
    Data["Synthetic retail sales"] --> Features["32 features including lags, rolling statistics, calendar and price"]
    Features --> Validation["Five walk-forward validation folds"]
    Validation --> Metrics["Compare CatBoost V3 with four baselines"]
```

Results from [walk_forward_v3_metrics.csv](ml/models/walk_forward_v3_metrics.csv)

| Model | MAE | RMSE | WAPE | R² |
| --- | ---: | ---: | ---: | ---: |
| Naive-1 | 120.28 | 154.20 | 87.94% | -1.05 |
| Seasonal Naive-7 | 118.31 | 151.72 | 86.50% | -0.98 |
| SMA-7 | 93.53 | 115.01 | 68.38% | -0.14 |
| SMA-28 (default) | 89.84 | 109.68 | 65.68% | -0.04 |
| **CatBoost V3 (Causal)** | **89.32** | **108.22** | **65.30%** | **-0.01** |

CatBoost reduced mean absolute error by **0.52 units** compared with SMA-28. WAPE fell by **0.38 percentage points**. Both models had negative R² on this synthetic benchmark. The small gain leaves the simpler moving average as the default. See the [forecasting methodology](docs/ml-methodology.md).

## Business Workflow

```mermaid
flowchart TD
    PO["Issue purchase order"] --> Receipt["Receive goods and increase stock"]
    Receipt --> Order["Create and pack sales order"]
    Order --> Ship["Ship goods and deduct stock"]
    Ship --> Invoice["Issue invoice"]
    Invoice --> Payment["Record payment"]
```

Sales returns replenish stock (`RETURN_IN`) and purchase returns deduct stock (`RETURN_OUT`), each writing an immutable `InventoryLog` entry. Dropping to or below `reorder_level` generates `LOW_STOCK` / `OUT_OF_STOCK` notifications automatically.

## Repository Structure

```text
smart-inventory-management-system/
├── backend/              # FastAPI app, Alembic migrations, auth, services, pytest, seed_demo.py
│   └── scripts/          # Local OAuth helper (generate_gmail_token.py)
├── frontend/             # React + Vite + Tailwind SPA, Vitest tests, Vercel config
├── ml/                   # Active CatBoost V3 model, feature pipeline, notebooks & metrics
├── docs/                 # DESIGN.md, database-schema.md, api-overview.md, ml-methodology.md, screenshots/
├── tests/e2e/            # Playwright end-to-end specifications
├── playwright.config.ts  # Playwright configuration
├── package.json          # Root Playwright devDependencies
└── vercel.json           # Root SPA rewrite config
```

## Local Installation

Use Python 3.11+, PostgreSQL and a Node.js version compatible with the frontend's Vite release. Create an empty local PostgreSQL database before starting.

```bash
git clone https://github.com/Parasgeed/smart-inventory-management-system.git
cd smart-inventory-management-system
cd backend
python -m venv venv
```

### Start the backend

Activate the environment with `source venv/bin/activate` on macOS or Linux, `source venv/Scripts/activate` in Git Bash or `.\venv\Scripts\Activate.ps1` in PowerShell.

```bash
python -m pip install -r requirements.txt
cp .env.example .env
```

In `backend/.env`, set `DATABASE_URL` to your local database, choose a random `JWT_SECRET_KEY` of at least 32 characters and set `ENV=development`. For local email previews, set `ALLOW_DEV_AUTH_LINKS=true`.

For a **new, empty database**, initialize the tables, seed roles and stamp the Alembic revision with the following command.

```bash
python init_db.py
```

For an existing database under Alembic management, back it up and run `alembic upgrade head` instead. To enable the optional demo, run `python seed_demo.py`, verify the sample data and set `DEMO_ENABLED=true`.

```bash
uvicorn app.main:app --reload
```

### Start the frontend

Open a second terminal at the repository root.

```bash
cd frontend
npm install
cp .env.example .env
```

Set `VITE_API_URL=http://127.0.0.1:8000/api/v1` in `frontend/.env` and run `npm run dev`. Open the [local login page](http://localhost:5173/login).

## Environment Variables

<details>
<summary><strong>Backend (<code>backend/.env</code>) & Frontend (<code>frontend/.env</code>) Tables</strong></summary>

| Variable | Required | Default / Example | Purpose |
| --- | :---: | --- | --- |
| `DATABASE_URL` | Yes | `postgresql://user:pass@host/db?sslmode=require` | PostgreSQL connection string |
| `JWT_SECRET_KEY` | Yes | 32+ random chars | Signing key for JWT access tokens |
| `ALGORITHM` | No | `HS256` | JWT signing algorithm (allowlisted) |
| `ENV` | No | `production` | Fail-closed runtime mode (`development`, `test`, `production`) |
| `FRONTEND_URL` | Yes (prod) | `https://app.example.com` | Base URL for verification/reset/invite links |
| `ALLOWED_ORIGINS` | Yes (prod) | `https://app.example.com` | Comma-separated CORS allowed origins |
| `AUTO_INIT_DB` | No | `false` (prod) | Run `create_all` & role seed on startup when `true` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | `15` | Access JWT lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | No | `30` | Refresh token lifetime |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN` | Prod email | Empty locally | Gmail API OAuth 2.0 credentials |
| `EMAIL_FROM` | Prod email | `no-reply@example.com` | Sender address for transactional emails |
| `DEMO_ENABLED` | No | `false` | Enables `POST /api/v1/auth/demo` after seeding |
| `DEMO_TOKEN_EXPIRE_MINUTES` | No | `30` | Demo JWT lifetime (clamped `1..60`) |
| `ALLOW_DEV_AUTH_LINKS` | No | `false` | Returns preview links off-prod when `ENV=development`/`test` |
| `TRUST_PROXY_HEADERS` | No | `false` (`true` on Render) | Reads rightmost valid `X-Forwarded-For` IP |
| `ENABLE_TEST_ROUTES`, `ENABLE_API_DOCS` | No | `false` | Disabled in production by default |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Optional | Empty | Razorpay payment gateway keys |
| `VITE_API_URL` (frontend) | Yes (prod) | `https://<backend>/api/v1` | Backend API base URL |

</details>

## API Overview

See the [route list and permissions matrix](docs/api-overview.md). Public rate limits are shown as requests per time window.

| Method | Route | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Database connectivity check |
| `POST` | `/api/v1/auth/signup` | Public (RL 5/60s) | Atomic workspace + owner creation |
| `POST` | `/api/v1/auth/login/json` | Public (RL 10/60s) | Password login issuing access + refresh tokens |
| `POST` | `/api/v1/auth/demo` | Public (RL 10/60s) | 30-min read-only NovaMart demo JWT |
| `GET` / `POST` | `/api/v1/products/` | Member / Admin | Product catalog & creation |
| `GET` / `POST` | `/api/v1/purchases/` | Member / Admin | Purchase orders & receiving |
| `GET` / `POST` | `/api/v1/sales-orders/` | Member / Staff+ | Sales orders, packing & shipping |
| `POST` | `/api/v1/forecast/demand` | Member (demo allowed) | Experimental multi-day demand simulation |
| `GET` | `/api/v1/reports/inventory` | Member | Inventory report (JSON / CSV) |
| `GET` | `/api/v1/notifications/` | Member | Low-stock & order notifications |

## Testing and Quality Assurance

The last reported run passed **191 automated tests**. Run each command from the repository root with dependencies installed. Use an isolated PostgreSQL database for end-to-end tests.

| Check | Command | Reported result |
| --- | --- | --- |
| Backend | `cd backend && pytest tests/ -q` | 138 passed |
| Frontend | `cd frontend && npx vitest run` | 46 passed |
| Chromium | `npx playwright test --project=chromium --workers=1` | 7 passed |
| ESLint | `cd frontend && npm run lint` | No errors or warnings |
| Frontend build | `cd frontend && npm run build` | Passed |

## Deployment

1. **Neon** — Back up or branch the database before migrations. Follow the initialization instructions for the database's current state.
2. **Render** — Use `backend/` as the service root. Configure the production environment, install dependencies and start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Confirm that `../ml/src` is available at runtime. Redeploy manually after ML-only changes if they do not trigger a build.
3. **Vercel** — Use `frontend/` as the project root, `npm run build` as the build command and `dist/` as the output directory. Set `VITE_API_URL` to the backend URL including `/api/v1`. Set the backend's `FRONTEND_URL` and `ALLOWED_ORIGINS` to the deployed frontend origin.
4. **Optional demo** — Seed and verify `novamart-demo` before enabling demo access. Run `python seed_demo.py --refresh` from `backend/` to update aging demo dates.

## Engineering Challenges

| Challenge | Solution |
| --- | --- |
| Multi-tenant data isolation | Added `organization_id` FKs + composite unique keys across 20 tables and enforced `get_current_membership` on protected organization routes |
| Database migration consistency | Made `f1a2b3c4d5e6` idempotent with `sa.inspect` guards & legacy `email_verified_at` backfill |
| Stale PostgreSQL SSL connections | Configured SQLAlchemy `pool_pre_ping=True`, `pool_recycle=300`, and TCP keepalives |
| JWT refresh token management | DB-backed SHA-256 rotating refresh tokens with family reuse revocation & Web Locks cross-tab refresh |
| Cross-origin SPA/API communication | Explicit CORS allowlists, Bearer JWT + refresh rotation, and Vercel SPA rewrites |
| Gmail OAuth integration | Stdlib `urllib.request` OAuth 2.0 refresh-token flow with header sanitization & secret-redacted logging |
| Time-series data leakage | Removed leaky `Demand_Change_1` feature and rebuilt causal 5-fold walk-forward V3 pipeline |
| Forecasting cold-start handling | Minimum 28-day continuous history check with readiness diagnostics and `SMA-28` fallback |
| Read-only demo access | Centralized deny-by-default endpoint allowlist (`posixpath.normpath` normalized) returning `403` on mutations/admin reads |
| Playwright subprocess log deadlock | Redirected `uvicorn` stdout to a file instead of an unread Windows `PIPE` |

## Known Limitations & Future Improvements

- **Forecasting:** CatBoost V3 offers only marginal gain over `SMA-28` on synthetic data; richer real-world retail history is required for stronger ML performance.
- **Cold starts:** Render free-tier instances sleep after inactivity, adding startup latency on the first request.
- **Demo mode:** Sessions expire after 30 minutes without refresh, `DEMO_ENABLED` defaults to `false`, and notification mark-as-read is intentionally disabled.
- **Future improvements:** Redis-backed distributed rate limiting for multi-worker scaling, `HttpOnly` cookie refresh tokens for same-site deployments, richer structured monitoring/alerting, and domain-specific forecasting retraining.

## Author

**Paras Ravishankar Geed**

B.Tech Computer Science and Engineering (Artificial Intelligence and Machine Learning)

Manipal University Jaipur

GitHub: [@Parasgeed](https://github.com/Parasgeed)

## License

No `LICENSE` file is currently present in this repository. All rights are reserved by the author unless a license is added later.
