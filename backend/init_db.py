"""Database bootstrap and initialization script.

Initializes tables using SQLAlchemy models and seeds default roles
and the default workspace organization idempotently.
Can be run locally or against a hosted database (such as Neon PostgreSQL).
"""
import os
import sys
from dotenv import load_dotenv
from sqlalchemy import func, text

# Ensure backend directory is in python path
backend_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, backend_dir)

load_dotenv()

from app.database.database import engine, Base, SessionLocal
import app.models  # noqa: F401 - register all SQLAlchemy models on Base.metadata
from app.models.role_model import Role
from app.models.organization_model import Organization

ALEMBIC_HEAD_REVISION = "f1a2b3c4d5e6"

DEFAULT_ROLES = [
    ("owner", "Workspace Owner"),
    ("admin", "Administrator"),
    ("manager", "Manager"),
    ("staff", "Staff"),
    ("user", "Standard User"),
    ("viewer", "Read-Only Viewer"),
]

DEFAULT_ORG_SLUG = "default"
DEFAULT_ORG_NAME = "Default Workspace"


def sync_roles_sequence(db) -> None:
    """Keep PostgreSQL roles_id_seq synchronized after any legacy explicit ID inserts."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text(
                "SELECT setval("
                "  pg_get_serial_sequence('roles', 'id'), "
                "  COALESCE((SELECT MAX(id) FROM roles), 1), "
                "  (SELECT COUNT(*) > 0 FROM roles)"
                ")"
            )
        )


def seed_roles(db) -> None:
    """Seed standard RBAC roles idempotently without hardcoding primary key IDs."""
    sync_roles_sequence(db)
    existing_names = {
        row[0].lower() for row in db.query(Role.name).all() if row[0]
    }
    created = 0
    for name, description in DEFAULT_ROLES:
        if name.lower() not in existing_names:
            db.add(Role(name=name, description=description))
            created += 1
    if created:
        db.commit()
        print(f"   Seeded {created} missing default role(s).")
    else:
        print("   All default roles already exist.")


def ensure_default_organization(db) -> Organization:
    """Ensure the default workspace organization exists and return it."""
    org = (
        db.query(Organization)
        .filter(func.lower(Organization.slug) == DEFAULT_ORG_SLUG)
        .first()
    )
    if org is None:
        org = Organization(
            name=DEFAULT_ORG_NAME,
            slug=DEFAULT_ORG_SLUG,
            plan="free",
            status="active",
        )
        db.add(org)
        db.commit()
        db.refresh(org)
        print(f"   Created default workspace organization (slug='{DEFAULT_ORG_SLUG}').")
    else:
        print(f"   Default workspace organization already exists (slug='{DEFAULT_ORG_SLUG}').")
    return org


def init_database() -> None:
    print("1. Creating database tables if they do not exist...")
    Base.metadata.create_all(bind=engine)
    print("   Tables verified.")

    print("2. Ensuring default roles and workspace organization...")
    db = SessionLocal()
    try:
        seed_roles(db)
        ensure_default_organization(db)
    finally:
        db.close()

    print(f"3. Stamping Alembic version to current head ({ALEMBIC_HEAD_REVISION})...")
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS alembic_version ("
                    "version_num VARCHAR(32) NOT NULL, "
                    "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)"
                    ")"
                )
            )
            current_version = conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
            if not current_version:
                conn.execute(
                    text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                    {"rev": ALEMBIC_HEAD_REVISION},
                )
                print(f"   Stamped alembic_version with '{ALEMBIC_HEAD_REVISION}'.")
            else:
                print(f"   alembic_version is currently: {current_version}")
    except Exception as e:
        print(f"   Note on alembic_version stamp: {e}")

    print("\nInitialization complete! Database is ready.")


if __name__ == "__main__":
    init_database()
