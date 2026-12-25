"""add_multi_tenant_saas_schema

Revision ID: f1a2b3c4d5e6
Revises: e8c9d0f1a234
Create Date: 2026-12-25 05:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "e8c9d0f1a234"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DOMAIN_TABLES = [
    "categories",
    "suppliers",
    "customers",
    "products",
    "purchases",
    "purchase_items",
    "purchase_returns",
    "purchase_return_items",
    "sales_orders",
    "sales_order_items",
    "sales_returns",
    "sales_return_items",
    "invoices",
    "invoice_items",
    "payments",
    "packages",
    "shipments",
    "inventory_logs",
    "notifications",
    "system_settings",
]

SEED_ROLES = [
    ("owner", "Workspace Owner"),
    ("admin", "Administrator"),
    ("manager", "Manager"),
    ("staff", "Staff"),
    ("user", "Standard User"),
    ("viewer", "Read-Only Viewer"),
]

# (table_name, single_col, composite_constraint_name, keep_non_unique_index_name)
UNIQUE_MIGRATIONS = [
    ("categories", "name", "uq_categories_org_name", None),
    ("suppliers", "email", "uq_suppliers_org_email", None),
    ("suppliers", "phone", "uq_suppliers_org_phone", None),
    ("suppliers", "gst_number", "uq_suppliers_org_gst_number", None),
    ("customers", "customer_code", "uq_customers_org_code", "ix_customers_customer_code"),
    ("products", "sku", "uq_products_org_sku", None),
    ("products", "barcode", "uq_products_org_barcode", None),
    ("purchases", "po_number", "uq_purchases_org_po_number", None),
    ("invoices", "invoice_number", "uq_invoices_org_number", "ix_invoices_invoice_number"),
    ("packages", "package_number", "uq_packages_org_number", None),
]


def _drop_single_column_unique(bind, table_name: str, col_name: str) -> None:
    """Drop any existing unique constraint or unique index covering exactly [col_name]."""
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"

    for uq in inspector.get_unique_constraints(table_name):
        if uq.get("column_names") == [col_name] and uq.get("name"):
            if is_sqlite:
                with op.batch_alter_table(table_name) as batch_op:
                    batch_op.drop_constraint(uq["name"], type_="unique")
            else:
                op.drop_constraint(uq["name"], table_name, type_="unique")

    for idx in inspector.get_indexes(table_name):
        if idx.get("duplicates_constraint"):
            continue
        if idx.get("unique") and idx.get("column_names") == [col_name] and idx.get("name"):
            op.drop_index(idx["name"], table_name=table_name)


def _table_exists(bind, table_name: str) -> bool:
    inspector = sa.inspect(bind)
    return table_name in inspector.get_table_names()


def _column_exists(bind, table_name: str, col_name: str) -> bool:
    inspector = sa.inspect(bind)
    return any(col.get("name") == col_name for col in inspector.get_columns(table_name))


def _fk_exists(bind, table_name: str, col_names: list[str]) -> bool:
    inspector = sa.inspect(bind)
    return any(fk.get("constrained_columns") == col_names for fk in inspector.get_foreign_keys(table_name))


def _unique_exists(bind, table_name: str, col_names: list[str], constraint_name: str | None = None) -> bool:
    inspector = sa.inspect(bind)
    for uq in inspector.get_unique_constraints(table_name):
        if uq.get("column_names") == col_names:
            return True
        if constraint_name and uq.get("name") == constraint_name:
            return True
    for idx in inspector.get_indexes(table_name):
        if idx.get("unique") and idx.get("column_names") == col_names:
            return True
        if constraint_name and idx.get("name") == constraint_name:
            return True
    return False


def _index_exists(bind, table_name: str, index_name: str) -> bool:
    """Check index existence including expression-based indexes (e.g., lower(email))."""
    dialect = bind.dialect.name
    if dialect == "postgresql":
        found = bind.execute(
            sa.text(
                "SELECT 1 FROM pg_indexes "
                "WHERE schemaname = current_schema() AND tablename = :t AND indexname = :i"
            ),
            {"t": table_name, "i": index_name},
        ).scalar()
        return found is not None
    if dialect == "sqlite":
        found = bind.execute(
            sa.text(
                "SELECT 1 FROM sqlite_master "
                "WHERE type = 'index' AND tbl_name = :t AND name = :i"
            ),
            {"t": table_name, "i": index_name},
        ).scalar()
        return found is not None
    inspector = sa.inspect(bind)
    return any(idx.get("name") == index_name for idx in inspector.get_indexes(table_name))


def _create_index_if_missing(bind, index_name: str, table_name: str, columns: list, unique: bool = False) -> None:
    if not _index_exists(bind, table_name, index_name):
        op.create_index(index_name, table_name, columns, unique=unique)


def _column_is_tz_aware(bind, table_name: str, col_name: str) -> bool:
    inspector = sa.inspect(bind)
    for col in inspector.get_columns(table_name):
        if col.get("name") == col_name:
            return bool(getattr(col.get("type"), "timezone", False))
    return False


def _sync_roles_sequence(bind) -> None:
    if bind.dialect.name == "postgresql":
        bind.execute(
            sa.text(
                "SELECT setval("
                "  pg_get_serial_sequence('roles', 'id'), "
                "  COALESCE((SELECT MAX(id) FROM roles), 1), "
                "  (SELECT COUNT(*) > 0 FROM roles)"
                ")"
            )
        )


def _seed_roles_and_default_org(bind) -> tuple[int, int]:
    """Ensure required roles and default organization exist; return (default_org_id, default_role_id)."""
    _sync_roles_sequence(bind)

    for role_name, role_desc in SEED_ROLES:
        existing = bind.execute(
            sa.text("SELECT id FROM roles WHERE LOWER(name) = LOWER(:name)"),
            {"name": role_name},
        ).scalar()
        if existing is None:
            bind.execute(
                sa.text(
                    "INSERT INTO roles (name, description, created_at, updated_at) "
                    "VALUES (:name, :description, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"name": role_name, "description": role_desc},
            )

    default_role_id = bind.execute(
        sa.text("SELECT id FROM roles WHERE LOWER(name) = 'user'")
    ).scalar()
    if default_role_id is None:
        default_role_id = bind.execute(sa.text("SELECT id FROM roles ORDER BY id LIMIT 1")).scalar()

    default_org_id = bind.execute(
        sa.text("SELECT id FROM organizations WHERE LOWER(slug) = 'default'")
    ).scalar()
    if default_org_id is None:
        bind.execute(
            sa.text(
                "INSERT INTO organizations (name, slug, plan, status, created_at, updated_at) "
                "VALUES ('Default Workspace', 'default', 'free', 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )
        default_org_id = bind.execute(
            sa.text("SELECT id FROM organizations WHERE LOWER(slug) = 'default'")
        ).scalar()

    return int(default_org_id), int(default_role_id)


def upgrade() -> None:
    """Upgrade schema to multi-tenant SaaS architecture (idempotent)."""
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Create new multi-tenant & auth tables (safe if create_all already created them)
    if not _table_exists(bind, "organizations"):
        op.create_table(
            "organizations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("slug", sa.String(length=100), nullable=False),
            sa.Column("plan", sa.String(length=50), server_default="free", nullable=False),
            sa.Column("status", sa.String(length=30), server_default="active", nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug", name="uq_organizations_slug"),
        )
    _create_index_if_missing(bind, "ix_organizations_id", "organizations", ["id"], unique=False)
    _create_index_if_missing(bind, "ix_organizations_slug", "organizations", ["slug"], unique=True)
    _create_index_if_missing(
        bind, "ix_organizations_slug_lower", "organizations", [sa.text("lower(slug)")], unique=True
    )

    if not _table_exists(bind, "memberships"):
        op.create_table(
            "memberships",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=30), server_default="active", nullable=False),
            sa.Column("invited_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["invited_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "organization_id", name="uq_memberships_user_org"),
        )
    _create_index_if_missing(bind, "ix_memberships_id", "memberships", ["id"], unique=False)
    _create_index_if_missing(bind, "ix_memberships_organization_id", "memberships", ["organization_id"], unique=False)
    _create_index_if_missing(bind, "ix_memberships_role_id", "memberships", ["role_id"], unique=False)
    _create_index_if_missing(bind, "ix_memberships_user_id", "memberships", ["user_id"], unique=False)

    if not _table_exists(bind, "invitations"):
        op.create_table(
            "invitations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("invited_by", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["invited_by"], ["users.id"]),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(bind, "ix_invitations_email", "invitations", ["email"], unique=False)
    _create_index_if_missing(bind, "ix_invitations_id", "invitations", ["id"], unique=False)
    _create_index_if_missing(bind, "ix_invitations_org_email", "invitations", ["organization_id", "email"], unique=False)
    _create_index_if_missing(bind, "ix_invitations_organization_id", "invitations", ["organization_id"], unique=False)
    _create_index_if_missing(bind, "ix_invitations_token_hash", "invitations", ["token_hash"], unique=True)

    if not _table_exists(bind, "one_time_tokens"):
        op.create_table(
            "one_time_tokens",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("purpose", sa.String(length=50), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.CheckConstraint(
                "purpose IN ('verify_email', 'reset_password')",
                name="ck_one_time_tokens_purpose",
            ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(bind, "ix_one_time_tokens_id", "one_time_tokens", ["id"], unique=False)
    _create_index_if_missing(bind, "ix_one_time_tokens_purpose", "one_time_tokens", ["purpose"], unique=False)
    _create_index_if_missing(bind, "ix_one_time_tokens_token_hash", "one_time_tokens", ["token_hash"], unique=True)
    _create_index_if_missing(bind, "ix_one_time_tokens_user_id", "one_time_tokens", ["user_id"], unique=False)
    _create_index_if_missing(
        bind, "ix_one_time_tokens_user_purpose", "one_time_tokens", ["user_id", "purpose"], unique=False
    )

    if not _table_exists(bind, "refresh_tokens"):
        op.create_table(
            "refresh_tokens",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("family_id", sa.String(length=64), nullable=False),
            sa.Column("user_agent", sa.String(length=512), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("replaced_by_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["replaced_by_id"], ["refresh_tokens.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(bind, "ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"], unique=False)
    _create_index_if_missing(bind, "ix_refresh_tokens_id", "refresh_tokens", ["id"], unique=False)
    _create_index_if_missing(
        bind, "ix_refresh_tokens_organization_id", "refresh_tokens", ["organization_id"], unique=False
    )
    _create_index_if_missing(bind, "ix_refresh_tokens_token_hash", "refresh_tokens", ["token_hash"], unique=True)
    _create_index_if_missing(bind, "ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)

    if not _table_exists(bind, "audit_logs"):
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=True),
            sa.Column("actor_user_id", sa.Integer(), nullable=True),
            sa.Column("event_type", sa.String(length=100), nullable=False),
            sa.Column("target_type", sa.String(length=100), nullable=True),
            sa.Column("target_id", sa.String(length=100), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=512), nullable=True),
            sa.Column("metadata_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(bind, "ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"], unique=False)
    _create_index_if_missing(bind, "ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    _create_index_if_missing(bind, "ix_audit_logs_event_type", "audit_logs", ["event_type"], unique=False)
    _create_index_if_missing(bind, "ix_audit_logs_id", "audit_logs", ["id"], unique=False)
    _create_index_if_missing(bind, "ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at"], unique=False)
    _create_index_if_missing(bind, "ix_audit_logs_organization_id", "audit_logs", ["organization_id"], unique=False)

    # 2. Ensure roles timestamps are timezone-aware (Postgres only, skip if already tz-aware)
    if is_postgres:
        if not _column_is_tz_aware(bind, "roles", "created_at"):
            op.alter_column(
                "roles",
                "created_at",
                type_=sa.DateTime(timezone=True),
                existing_type=sa.DateTime(timezone=False),
                postgresql_using="created_at AT TIME ZONE 'UTC'",
            )
        if not _column_is_tz_aware(bind, "roles", "updated_at"):
            op.alter_column(
                "roles",
                "updated_at",
                type_=sa.DateTime(timezone=True),
                existing_type=sa.DateTime(timezone=False),
                postgresql_using="updated_at AT TIME ZONE 'UTC'",
            )

    # 3. Seed roles & legacy default organization
    default_org_id, default_role_id = _seed_roles_and_default_org(bind)

    # 4. Alter users table & backfill
    added_email_verified_col = not _column_exists(bind, "users", "email_verified_at")

    user_new_columns = [
        ("full_name", sa.Column("full_name", sa.String(length=255), nullable=True)),
        ("organization_id", sa.Column("organization_id", sa.Integer(), nullable=True)),
        ("email_verified_at", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True)),
        ("last_login_at", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True)),
        ("password_changed_at", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True)),
        (
            "failed_login_attempts",
            sa.Column("failed_login_attempts", sa.Integer(), server_default="0", nullable=False),
        ),
        ("locked_until", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)),
        (
            "token_version",
            sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
        ),
        ("deleted_at", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for col_name, col_def in user_new_columns:
        if not _column_exists(bind, "users", col_name):
            op.add_column("users", col_def)

    # Grandfathered verification for pre-migration legacy users so they aren't locked out by email-verify gate
    if added_email_verified_col:
        bind.execute(
            sa.text("UPDATE users SET email_verified_at = CURRENT_TIMESTAMP WHERE email_verified_at IS NULL")
        )

    bind.execute(sa.text("UPDATE users SET is_active = :val WHERE is_active IS NULL"), {"val": True})
    bind.execute(
        sa.text("UPDATE users SET role_id = :role_id WHERE role_id IS NULL"),
        {"role_id": default_role_id},
    )
    bind.execute(
        sa.text("UPDATE users SET organization_id = :org_id WHERE organization_id IS NULL"),
        {"org_id": default_org_id},
    )

    users_has_org_fk = _fk_exists(bind, "users", ["organization_id"])
    if is_sqlite:
        with op.batch_alter_table("users") as batch_op:
            batch_op.alter_column(
                "is_active",
                existing_type=sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
            batch_op.alter_column("role_id", existing_type=sa.Integer(), nullable=False)
            if not users_has_org_fk:
                batch_op.create_foreign_key(
                    "fk_users_organization_id",
                    "organizations",
                    ["organization_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
    else:
        op.alter_column(
            "users",
            "is_active",
            existing_type=sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        )
        op.alter_column("users", "role_id", existing_type=sa.Integer(), nullable=False)
        if not users_has_org_fk:
            op.create_foreign_key(
                "fk_users_organization_id",
                "users",
                "organizations",
                ["organization_id"],
                ["id"],
                ondelete="SET NULL",
            )

    _create_index_if_missing(bind, "ix_users_organization_id", "users", ["organization_id"], unique=False)
    _create_index_if_missing(
        bind, "ix_users_email_lower", "users", [sa.text("lower(email)")], unique=True
    )
    _create_index_if_missing(
        bind, "ix_users_username_lower", "users", [sa.text("lower(username)")], unique=True
    )

    # 5. Backfill memberships from existing users
    users_rows = bind.execute(sa.text("SELECT id, role_id, organization_id FROM users")).fetchall()
    for user_id, role_id, org_id in users_rows:
        target_org = org_id or default_org_id
        exists = bind.execute(
            sa.text(
                "SELECT id FROM memberships WHERE user_id = :user_id AND organization_id = :org_id"
            ),
            {"user_id": user_id, "org_id": target_org},
        ).scalar()
        if exists is None:
            bind.execute(
                sa.text(
                    "INSERT INTO memberships (user_id, organization_id, role_id, status, created_at, updated_at) "
                    "VALUES (:user_id, :org_id, :role_id, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"user_id": user_id, "org_id": target_org, "role_id": role_id or default_role_id},
            )

    # 6. Add organization_id, backfill, enforce NOT NULL + FK + index on all domain tables
    for table_name in DOMAIN_TABLES:
        if not _column_exists(bind, table_name, "organization_id"):
            op.add_column(table_name, sa.Column("organization_id", sa.Integer(), nullable=True))
        bind.execute(
            sa.text(f"UPDATE {table_name} SET organization_id = :org_id WHERE organization_id IS NULL"),
            {"org_id": default_org_id},
        )
        has_fk = _fk_exists(bind, table_name, ["organization_id"])
        if is_sqlite:
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
                if not has_fk:
                    batch_op.create_foreign_key(
                        f"fk_{table_name}_organization_id",
                        "organizations",
                        ["organization_id"],
                        ["id"],
                    )
        else:
            op.alter_column(table_name, "organization_id", existing_type=sa.Integer(), nullable=False)
            if not has_fk:
                op.create_foreign_key(
                    f"fk_{table_name}_organization_id",
                    table_name,
                    "organizations",
                    ["organization_id"],
                    ["id"],
                )
        _create_index_if_missing(
            bind, f"ix_{table_name}_organization_id", table_name, ["organization_id"], unique=False
        )

    # 7. Switch system_settings primary key to composite (organization_id, key)
    inspector = sa.inspect(bind)
    pk_info = inspector.get_pk_constraint("system_settings")
    pk_cols = set(pk_info.get("constrained_columns") or [])
    if pk_cols != {"organization_id", "key"}:
        pk_name = pk_info.get("name")
        if is_sqlite:
            with op.batch_alter_table("system_settings") as batch_op:
                if pk_name:
                    batch_op.drop_constraint(pk_name, type_="primary")
                batch_op.create_primary_key("pk_system_settings", ["organization_id", "key"])
        else:
            if pk_name:
                op.drop_constraint(pk_name, "system_settings", type_="primary")
            op.create_primary_key("pk_system_settings", "system_settings", ["organization_id", "key"])

    # 8. Replace global unique constraints with composite per-tenant unique constraints
    for table_name, col_name, uq_name, keep_idx in UNIQUE_MIGRATIONS:
        _drop_single_column_unique(bind, table_name, col_name)
        if not _unique_exists(bind, table_name, ["organization_id", col_name], uq_name):
            if is_sqlite:
                with op.batch_alter_table(table_name) as batch_op:
                    batch_op.create_unique_constraint(uq_name, ["organization_id", col_name])
            else:
                op.create_unique_constraint(uq_name, table_name, ["organization_id", col_name])
        if keep_idx:
            _create_index_if_missing(bind, keep_idx, table_name, [col_name], unique=False)

    # 9. Add tenant-scoped inventory log timestamp index
    _create_index_if_missing(
        bind,
        "ix_inventory_logs_org_timestamp",
        "inventory_logs",
        ["organization_id", "timestamp"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema back to single-tenant structure."""
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    is_postgres = bind.dialect.name == "postgresql"

    op.drop_index("ix_inventory_logs_org_timestamp", table_name="inventory_logs")

    # Restore global unique constraints on domain tables
    for table_name, col_name, uq_name, keep_idx in reversed(UNIQUE_MIGRATIONS):
        if keep_idx and _index_exists(bind, table_name, keep_idx):
            op.drop_index(keep_idx, table_name=table_name)
        if is_sqlite:
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.drop_constraint(uq_name, type_="unique")
                batch_op.create_unique_constraint(f"uq_{table_name}_{col_name}", [col_name])
        else:
            op.drop_constraint(uq_name, table_name, type_="unique")
            op.create_unique_constraint(f"uq_{table_name}_{col_name}", table_name, [col_name])

    # Restore system_settings PK to (key)
    if is_sqlite:
        with op.batch_alter_table("system_settings") as batch_op:
            batch_op.drop_constraint("pk_system_settings", type_="primary")
            batch_op.create_primary_key("system_settings_pkey", ["key"])
    else:
        op.drop_constraint("pk_system_settings", "system_settings", type_="primary")
        op.create_primary_key("system_settings_pkey", "system_settings", ["key"])

    # Drop organization_id from all domain tables
    for table_name in reversed(DOMAIN_TABLES):
        op.drop_index(f"ix_{table_name}_organization_id", table_name=table_name)
        if is_sqlite:
            with op.batch_alter_table(table_name) as batch_op:
                batch_op.drop_constraint(f"fk_{table_name}_organization_id", type_="foreignkey")
                batch_op.drop_column("organization_id")
        else:
            op.drop_constraint(f"fk_{table_name}_organization_id", table_name, type_="foreignkey")
            op.drop_column(table_name, "organization_id")

    # Revert users table changes
    op.drop_index("ix_users_username_lower", table_name="users")
    op.drop_index("ix_users_email_lower", table_name="users")
    op.drop_index("ix_users_organization_id", table_name="users")

    if is_sqlite:
        with op.batch_alter_table("users") as batch_op:
            batch_op.drop_constraint("fk_users_organization_id", type_="foreignkey")
            batch_op.alter_column("role_id", existing_type=sa.Integer(), nullable=True)
            batch_op.alter_column("is_active", existing_type=sa.Boolean(), nullable=True, server_default=None)
            for col in (
                "deleted_at",
                "token_version",
                "locked_until",
                "failed_login_attempts",
                "password_changed_at",
                "last_login_at",
                "email_verified_at",
                "organization_id",
                "full_name",
            ):
                batch_op.drop_column(col)
    else:
        op.drop_constraint("fk_users_organization_id", "users", type_="foreignkey")
        op.alter_column("users", "role_id", existing_type=sa.Integer(), nullable=True)
        op.alter_column("users", "is_active", existing_type=sa.Boolean(), nullable=True, server_default=None)
        for col in (
            "deleted_at",
            "token_version",
            "locked_until",
            "failed_login_attempts",
            "password_changed_at",
            "last_login_at",
            "email_verified_at",
            "organization_id",
            "full_name",
        ):
            op.drop_column("users", col)

    # Revert roles timestamps on Postgres
    if is_postgres:
        op.alter_column(
            "roles",
            "updated_at",
            type_=sa.DateTime(timezone=False),
            existing_type=sa.DateTime(timezone=True),
        )
        op.alter_column(
            "roles",
            "created_at",
            type_=sa.DateTime(timezone=False),
            existing_type=sa.DateTime(timezone=True),
        )

    # Drop new tables in reverse dependency order
    op.drop_index("ix_audit_logs_organization_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_event_type", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_token_hash", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_organization_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index("ix_one_time_tokens_user_purpose", table_name="one_time_tokens")
    op.drop_index("ix_one_time_tokens_user_id", table_name="one_time_tokens")
    op.drop_index("ix_one_time_tokens_token_hash", table_name="one_time_tokens")
    op.drop_index("ix_one_time_tokens_purpose", table_name="one_time_tokens")
    op.drop_index("ix_one_time_tokens_id", table_name="one_time_tokens")
    op.drop_table("one_time_tokens")

    op.drop_index("ix_invitations_token_hash", table_name="invitations")
    op.drop_index("ix_invitations_organization_id", table_name="invitations")
    op.drop_index("ix_invitations_org_email", table_name="invitations")
    op.drop_index("ix_invitations_id", table_name="invitations")
    op.drop_index("ix_invitations_email", table_name="invitations")
    op.drop_table("invitations")

    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_index("ix_memberships_role_id", table_name="memberships")
    op.drop_index("ix_memberships_organization_id", table_name="memberships")
    op.drop_index("ix_memberships_id", table_name="memberships")
    op.drop_table("memberships")

    op.drop_index("ix_organizations_slug_lower", table_name="organizations")
    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_index("ix_organizations_id", table_name="organizations")
    op.drop_table("organizations")
