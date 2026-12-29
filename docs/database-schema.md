# Database Schema Reference

Detailed table reference for the Smart Inventory Management System (PostgreSQL / Neon, SQLAlchemy 2.0, Alembic head `f1a2b3c4d5e6`).

## Multi-Tenant Isolation Model

Every business domain table carries a non-nullable, indexed `organization_id` foreign key referencing `organizations.id`. All unique business identifiers (SKUs, barcodes, category names, PO numbers, invoice numbers, supplier contacts, customer codes, and system setting keys) are enforced via **composite per-tenant unique constraints** so separate workspaces can independently reuse the same codes without conflict.

## Tables (28 Total)

### Multi-Tenant & Security Core (6 Tables)

| Table | Purpose | Key Constraints / Notes |
| --- | --- | --- |
| `organizations` | Tenant workspaces | Unique `slug` + functional unique index `LOWER(slug)`; `plan` (`free`, `demo`, etc.); `status` (`active`) |
| `roles` | RBAC roles | Seeded idempotently: `owner`, `admin`, `manager`, `staff`, `user`, `viewer` |
| `users` | User accounts | Functional unique indexes `LOWER(email)` & `LOWER(username)`; `is_active NOT NULL`, `token_version`, `email_verified_at`, `failed_login_attempts`, `locked_until`, `password_changed_at`, `deleted_at` |
| `memberships` | User ↔ Organization ↔ Role join | Unique `(user_id, organization_id)`; source of truth for workspace authorization |
| `invitations` | Pending team invites | SHA-256 `token_hash` (unique), `expires_at`, `accepted_at`, `revoked_at`, `invited_by` |
| `one_time_tokens` | Email verify & password reset | `CHECK (purpose IN ('verify_email', 'reset_password'))`, SHA-256 `token_hash` (unique), `expires_at`, `used_at` |
| `refresh_tokens` | Rotating session tokens | SHA-256 `token_hash` (unique), `family_id` for reuse detection, `replaced_by_id`, `revoked_at`, `ip_address`, `user_agent` |
| `audit_logs` | Auth & admin event trail | `organization_id`, `actor_user_id`, `event_type`, `target_type`, `target_id`, secret-redacted `metadata_json` |

### Domain Tables (20 Tenant-Scoped Tables)

| Table | Composite Per-Tenant Constraint / Key |
| --- | --- |
| `categories` | `UNIQUE (organization_id, name)` |
| `suppliers` | `UNIQUE (organization_id, email)`, `(organization_id, phone)`, `(organization_id, gst_number)` |
| `customers` | `UNIQUE (organization_id, customer_code)` |
| `products` | `UNIQUE (organization_id, sku)`, `(organization_id, barcode)` |
| `purchases` | `UNIQUE (organization_id, po_number)` |
| `purchase_items` | FK `organization_id`, `purchase_id`, `product_id` |
| `purchase_returns` | FK `organization_id`, `purchase_id` |
| `purchase_return_items` | FK `organization_id`, `purchase_return_id`, `product_id` |
| `sales_orders` | FK `organization_id`, `customer_id`, `user_id` |
| `sales_order_items` | FK `organization_id`, `sales_order_id`, `product_id` |
| `sales_returns` | FK `organization_id`, `sales_order_id` |
| `sales_return_items` | FK `organization_id`, `sales_return_id`, `product_id` |
| `invoices` | `UNIQUE (organization_id, invoice_number)`; unique 1:1 `sales_order_id` |
| `invoice_items` | FK `organization_id`, `invoice_id`, `product_id` |
| `payments` | FK `organization_id`, `invoice_id` |
| `packages` | `UNIQUE (organization_id, package_number)` |
| `shipments` | FK `organization_id`, `package_id` |
| `inventory_logs` | Index `ix_inventory_logs_org_timestamp (organization_id, timestamp)` |
| `notifications` | Scoped by `(organization_id, user_id)` |
| `system_settings` | Composite primary key `(organization_id, key)` |

## Transaction & Stock Integrity

- Product quantities cannot be overwritten directly via `PUT /api/v1/products/{id}` — changes flow through stock adjustments, purchase receipts, sales shipments, and returns, recording an `InventoryLog` row with `previous_quantity`, `quantity_changed`, and `new_quantity`.
- Invoice payments lock the `Invoice` row with `SELECT ... FOR UPDATE` (`with_for_update()`) inside the transaction before validating `balance_due`.
- Refresh tokens, one-time tokens, and invitations use `with_for_update()` to prevent concurrent replay races.

## Initializing a Fresh Database vs. Upgrading Existing Databases

The earliest legacy Alembic baseline revision (`5d87f6265054`) assumes domain tables already exist.

- **Fresh empty database:**
  ```bash
  cd backend
  python init_db.py
  ```
  `init_db.py` creates all tables from SQLAlchemy metadata, seeds the 6 roles idempotently (syncing PostgreSQL `roles_id_seq`), ensures the default workspace exists, and stamps `alembic_version` to `f1a2b3c4d5e6`.
- **Existing pre-multi-tenant database:**
  ```bash
  cd backend
  alembic upgrade head
  ```
  Migration `f1a2b3c4d5e6` is idempotent, creates the new multi-tenant tables if missing, backfills existing data into `Default Workspace` (`slug='default'`), backfills `email_verified_at` for legacy users, swaps global unique constraints to composite per-tenant constraints, and converts `system_settings` to `(organization_id, key)`.
