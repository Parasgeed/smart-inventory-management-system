"""Comprehensive tests for the Explore Demo (NovaMart Retail) feature.

Uses isolated in-memory SQLite (StaticPool) — zero leftover .db files.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os

from fastapi.testclient import TestClient
from jose import jwt
import pytest
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure test environment variables are configured before importing app
os.environ.setdefault("ENV", "test")
os.environ.setdefault("ALLOW_DEV_AUTH_LINKS", "true")
os.environ.setdefault("AUTO_INIT_DB", "false")
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-for-automated-qa-suite-min-32-chars",
)

from app.auth.auth import (
    ALGORITHM,
    DEMO_ORG_SLUG,
    DEMO_RESTRICTED_MESSAGE,
    DEMO_USER_EMAIL,
    SECRET_KEY,
    create_access_token,
)
from app.auth.rate_limit import reset_rate_limits
from app.database.database import Base, get_db
from app.main import app
from app.models.audit_log_model import AuditLog
from app.models.category_model import Category
from app.models.inventory_log_model import InventoryLog
from app.models.organization_model import Organization
from app.models.product_model import Product
from app.models.role_model import Role
from app.models.supplier_model import Supplier
from app.models.user_model import User
from seed_demo import seed_demo


def _make_in_memory_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    for name, desc in [
        ("owner", "Workspace Owner"),
        ("admin", "Administrator"),
        ("manager", "Manager"),
        ("staff", "Staff"),
        ("user", "Standard User"),
        ("viewer", "Read-Only Viewer"),
    ]:
        db.add(Role(name=name, description=desc))
    db.commit()
    db.close()
    return engine, TestingSessionLocal


def _override_db(TestingSessionLocal):
    def _get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    return _get_db


@pytest.fixture
def empty_demo_env(monkeypatch):
    """Fresh in-memory SQLite DB with roles only (demo NOT seeded)."""
    monkeypatch.setenv("DEMO_ENABLED", "true")
    monkeypatch.setenv("ALLOW_DEV_AUTH_LINKS", "true")
    engine, SessionLocal = _make_in_memory_env()

    previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = _override_db(SessionLocal)
    reset_rate_limits()

    client = TestClient(app)
    try:
        yield {"client": client, "SessionLocal": SessionLocal, "engine": engine}
    finally:
        reset_rate_limits()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(scope="module")
def seeded_demo_shared():
    """Module-scoped in-memory SQLite DB seeded once via seed_demo()."""
    engine, SessionLocal = _make_in_memory_env()
    db = SessionLocal()
    summary = seed_demo(db=db)
    db.close()
    try:
        yield {"SessionLocal": SessionLocal, "engine": engine, "summary": summary}
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def demo_env(seeded_demo_shared, monkeypatch):
    """Per-test TestClient bound to the seeded in-memory NovaMart Retail DB."""
    monkeypatch.setenv("DEMO_ENABLED", "true")
    monkeypatch.setenv("ALLOW_DEV_AUTH_LINKS", "true")
    SessionLocal = seeded_demo_shared["SessionLocal"]

    previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = _override_db(SessionLocal)
    reset_rate_limits()

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "SessionLocal": SessionLocal,
            "summary": seeded_demo_shared["summary"],
        }
    finally:
        reset_rate_limits()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def _get_demo_token(client: TestClient) -> str:
    res = client.post("/api/v1/auth/demo")
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


# ---------------------------------------------------------------------------
# 1. Feature flag & unseeded safeguards
# ---------------------------------------------------------------------------
def test_demo_disabled_returns_503(demo_env, monkeypatch):
    monkeypatch.setenv("DEMO_ENABLED", "false")
    res = demo_env["client"].post("/api/v1/auth/demo")
    assert res.status_code == 503
    assert "disabled" in res.json()["detail"].lower()


def test_demo_enabled_but_not_seeded_returns_503(empty_demo_env):
    res = empty_demo_env["client"].post("/api/v1/auth/demo")
    assert res.status_code == 503
    assert "not yet seeded" in res.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 2. Demo JWT issuance, audit log, rate limit, expiry
# ---------------------------------------------------------------------------
def test_demo_login_issues_30min_jwt_and_logs_audit(demo_env):
    client = demo_env["client"]
    SessionLocal = demo_env["SessionLocal"]

    res = client.post("/api/v1/auth/demo")
    assert res.status_code == 200
    body = res.json()

    assert "access_token" in body
    assert "refresh_token" not in body
    assert body.get("user", {}).get("role_name") == "viewer" or body.get("user", {}).get("role") == "viewer"

    payload = jwt.decode(body["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
    assert payload["exp"] - payload["iat"] == 1800
    assert payload["is_demo"] is True
    assert payload["role"] == "viewer"
    assert payload["sub"] == DEMO_USER_EMAIL

    db = SessionLocal()
    try:
        log = (
            db.query(AuditLog)
            .filter(AuditLog.event_type == "auth.demo.login")
            .order_by(AuditLog.id.desc())
            .first()
        )
        assert log is not None
        assert log.organization_id == demo_env["summary"]["organization_id"]
    finally:
        db.close()


def test_demo_rate_limit_11th_request_returns_429(demo_env):
    client = demo_env["client"]
    for i in range(10):
        res = client.post("/api/v1/auth/demo")
        assert res.status_code == 200, f"Request {i + 1} failed: {res.status_code}"

    res_11 = client.post("/api/v1/auth/demo")
    assert res_11.status_code == 429


def test_expired_demo_jwt_returns_401(demo_env):
    client = demo_env["client"]
    SessionLocal = demo_env["SessionLocal"]

    db = SessionLocal()
    try:
        demo_user = db.query(User).filter(func.lower(User.email) == DEMO_USER_EMAIL).first()
        assert demo_user is not None
        issued_at = datetime.now(timezone.utc) - timedelta(minutes=35)
        expired_token = create_access_token(
            data={
                "sub": demo_user.email,
                "user_id": demo_user.id,
                "org_id": demo_user.organization_id,
                "role_id": demo_user.role_id,
                "role": "viewer",
                "token_version": demo_user.token_version or 0,
            },
            expires_delta=timedelta(minutes=30),
            issued_at=issued_at,
            is_demo=True,
        )
    finally:
        db.close()

    res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# 3. Password login & account recovery protections for demo account
# ---------------------------------------------------------------------------
def test_password_login_rejected_for_demo_user(demo_env):
    res = demo_env["client"].post(
        "/api/v1/auth/login/json",
        json={"email": DEMO_USER_EMAIL, "password": "AnyPassword123!"},
    )
    assert res.status_code == 401


def test_forgot_password_and_resend_verification_hide_dev_links_for_demo(demo_env):
    client = demo_env["client"]

    fp_res = client.post("/api/v1/auth/forgot-password", json={"email": DEMO_USER_EMAIL})
    assert fp_res.status_code == 200
    fp_body = fp_res.json()
    assert not any(k.startswith("dev_") for k in fp_body.keys())
    assert "dev_reset_url" not in fp_body

    rv_res = client.post("/api/v1/auth/resend-verification", json={"email": DEMO_USER_EMAIL})
    assert rv_res.status_code == 200
    rv_body = rv_res.json()
    assert not any(k.startswith("dev_") for k in rv_body.keys())
    assert "dev_verification_url" not in rv_body


# ---------------------------------------------------------------------------
# 4. Deny-by-default authorization
# ---------------------------------------------------------------------------
ALLOWED_GET_ENDPOINTS = [
    "/api/v1/auth/me",
    "/api/v1/settings/public",
    "/api/v1/dashboard/summary",
    "/api/v1/products/",
    "/api/v1/categories/",
    "/api/v1/suppliers/",
    "/api/v1/customers/",
    "/api/v1/purchases/",
    "/api/v1/sales-orders/",
    "/api/v1/invoices/",
    "/api/v1/payments/",
    "/api/v1/inventory-logs/",
    "/api/v1/reports/inventory",
    "/api/v1/search?q=mo",
    "/api/v1/notifications/",
    "/api/v1/forecast/readiness",
]


@pytest.mark.parametrize("endpoint", ALLOWED_GET_ENDPOINTS)
def test_demo_allowed_get_endpoints_return_200(demo_env, endpoint):
    client = demo_env["client"]
    token = _get_demo_token(client)
    res = client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200, f"GET {endpoint} returned {res.status_code}: {res.text}"


def test_demo_allowed_post_forecast_demand_and_logout(demo_env):
    client = demo_env["client"]
    SessionLocal = demo_env["SessionLocal"]
    token = _get_demo_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Find a seeded fast-moving SKU (e.g. NMR-ELC-001)
    db = SessionLocal()
    try:
        fast_sku = (
            db.query(Product)
            .filter(
                Product.organization_id == demo_env["summary"]["organization_id"],
                Product.sku == "NMR-ELC-001",
            )
            .first()
        )
        assert fast_sku is not None
        fast_product_id = fast_sku.id
    finally:
        db.close()

    fc_res = client.post(
        "/api/v1/forecast/demand",
        headers=headers,
        json={
            "product_id": fast_product_id,
            "horizon_days": 14,
            "model_preference": "CATBOOST_V3_EXPERIMENTAL",
        },
    )
    assert fc_res.status_code == 200, fc_res.text
    fc_body = fc_res.json()
    assert fc_body.get("forecast_method") == "CATBOOST_V3_EXPERIMENTAL", fc_body

    logout_res = client.post("/api/v1/auth/logout", headers=headers)
    assert logout_res.status_code in (200, 204), logout_res.text


BLOCKED_ADMIN_GET_ENDPOINTS = [
    "/api/v1/auth/users",
    "/api/v1/auth/audit-logs",
    "/api/v1/auth/invitations",
    "/api/v1/auth/roles",
    "/api/v1/auth/admin-only",
    "/api/v1/settings/",
]


@pytest.mark.parametrize("endpoint", BLOCKED_ADMIN_GET_ENDPOINTS)
def test_demo_blocked_admin_get_endpoints_return_403(demo_env, endpoint):
    client = demo_env["client"]
    token = _get_demo_token(client)
    res = client.get(endpoint, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403, f"GET {endpoint} returned {res.status_code}: {res.text}"
    assert res.json().get("detail") == DEMO_RESTRICTED_MESSAGE


BLOCKED_MUTATIONS = [
    ("POST", "/api/v1/products/", {"name": "Hack", "sku": "HACK-1", "cost_price": 10, "selling_price": 20}),
    ("POST", "/api/v1/suppliers/", {"name": "Hack Supplier"}),
    ("POST", "/api/v1/sales-orders/", {"items": []}),
    ("POST", "/api/v1/invoices/", {"sales_order_id": 1}),
    ("POST", "/api/v1/payments/razorpay/create-order", {"invoice_id": 1}),
    ("PUT", "/api/v1/notifications/read-all", None),
    ("PUT", "/api/v1/settings/", {"settings": {}}),
    ("POST", "/api/v1/auth/change-password", {"current_password": "a", "new_password": "b"}),
    ("POST", "/api/v1/auth/logout-all", None),
    ("POST", "/api/v1/auth/invitations", {"email": "x@example.com", "role_id": 1}),
]


@pytest.mark.parametrize("method,endpoint,payload", BLOCKED_MUTATIONS)
def test_demo_blocked_mutations_return_403(demo_env, method, endpoint, payload):
    client = demo_env["client"]
    token = _get_demo_token(client)
    headers = {"Authorization": f"Bearer {token}"}
    res = client.request(method, endpoint, headers=headers, json=payload)
    assert res.status_code == 403, f"{method} {endpoint} returned {res.status_code}: {res.text}"
    assert res.json().get("detail") == DEMO_RESTRICTED_MESSAGE


def test_demo_path_traversal_blocked_403(demo_env):
    client = demo_env["client"]
    token = _get_demo_token(client)
    # Send raw unnormalized path via httpx request so Starlette sees /products/../settings/
    res = client.get(
        "/api/v1/products/../settings/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403, f"Path traversal returned {res.status_code}: {res.text}"


# ---------------------------------------------------------------------------
# 5. Cross-tenant isolation
# ---------------------------------------------------------------------------
def test_demo_cross_tenant_isolation(demo_env):
    client = demo_env["client"]
    SessionLocal = demo_env["SessionLocal"]

    db = SessionLocal()
    try:
        other_org = db.query(Organization).filter(Organization.slug == "other-corp").first()
        if other_org is None:
            other_org = Organization(name="Other Corp", slug="other-corp", plan="standard", status="active")
            db.add(other_org)
            db.flush()

            other_cat = Category(organization_id=other_org.id, name="Other Secret Category", description="Private")
            other_sup = Supplier(
                organization_id=other_org.id,
                name="Other Secret Supplier",
                phone="9999900001",
                is_active=True,
            )
            db.add_all([other_cat, other_sup])
            db.flush()

            other_prod = Product(
                organization_id=other_org.id,
                name="Other Secret Product",
                sku="OTH-SEC-001",
                quantity=50,
                cost_price=Decimal("100.00"),
                selling_price=Decimal("200.00"),
                reorder_level=10,
                category_id=other_cat.id,
                supplier_id=other_sup.id,
            )
            db.add(other_prod)
            db.commit()
            db.refresh(other_cat)
            db.refresh(other_sup)
            db.refresh(other_prod)
        else:
            other_cat = db.query(Category).filter(Category.organization_id == other_org.id).first()
            other_sup = db.query(Supplier).filter(Supplier.organization_id == other_org.id).first()
            other_prod = db.query(Product).filter(Product.organization_id == other_org.id).first()

        other_cat_id = other_cat.id
        other_sup_id = other_sup.id
        other_prod_id = other_prod.id
    finally:
        db.close()

    token = _get_demo_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # List endpoints contain 0 rows from other-corp
    def _extract_list(payload):
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("items", "data", "products", "suppliers", "categories"):
                if isinstance(payload.get(key), list):
                    return payload[key]
        raise AssertionError(f"Unexpected list response shape: {type(payload)} keys={list(payload.keys()) if isinstance(payload, dict) else None}")

    prods_res = client.get("/api/v1/products/?limit=200", headers=headers)
    assert prods_res.status_code == 200, prods_res.text
    prod_items = _extract_list(prods_res.json())
    assert all(p["id"] != other_prod_id and p["sku"] != "OTH-SEC-001" for p in prod_items)

    sups_res = client.get("/api/v1/suppliers/?limit=200", headers=headers)
    assert sups_res.status_code == 200, sups_res.text
    sup_items = _extract_list(sups_res.json())
    assert all(s["id"] != other_sup_id for s in sup_items)

    cats_res = client.get("/api/v1/categories/?limit=200", headers=headers)
    assert cats_res.status_code == 200, cats_res.text
    cat_items = _extract_list(cats_res.json())
    assert all(c["id"] != other_cat_id for c in cat_items)

    # Direct ID access returns 404
    assert client.get(f"/api/v1/products/{other_prod_id}", headers=headers).status_code == 404
    assert client.get(f"/api/v1/suppliers/{other_sup_id}", headers=headers).status_code == 404
    assert client.get(f"/api/v1/categories/{other_cat_id}", headers=headers).status_code == 404


# ---------------------------------------------------------------------------
# 6. seed_demo() idempotency, stock reconciliation, conflict safety
# ---------------------------------------------------------------------------
def test_seed_demo_idempotency_and_stock_reconciliation(seeded_demo_shared):
    SessionLocal = seeded_demo_shared["SessionLocal"]
    first_counts = seeded_demo_shared["summary"]["counts"]
    org_id = seeded_demo_shared["summary"]["organization_id"]

    # Second run is a clean no-op
    db = SessionLocal()
    try:
        second_summary = seed_demo(db=db)
        assert second_summary["status"] == "already_seeded"
        assert second_summary["counts"] == first_counts

        # Stock reconciliation for every product in demo org
        products = db.query(Product).filter(Product.organization_id == org_id).all()
        assert len(products) >= 60

        sums = dict(
            db.query(InventoryLog.product_id, func.coalesce(func.sum(InventoryLog.quantity_changed), 0))
            .filter(InventoryLog.organization_id == org_id)
            .group_by(InventoryLog.product_id)
            .all()
        )
        for p in products:
            expected_qty = sums.get(p.id, 0)
            assert p.quantity >= 0, f"Product {p.sku} has negative stock: {p.quantity}"
            assert p.quantity == expected_qty, (
                f"Product {p.sku} quantity mismatch: product.quantity={p.quantity}, "
                f"sum(inventory_logs)={expected_qty}"
            )
    finally:
        db.close()


def test_seed_demo_conflict_raises_runtime_error_without_modifying_data(empty_demo_env):
    SessionLocal = empty_demo_env["SessionLocal"]
    db = SessionLocal()
    try:
        real_org = Organization(
            name="Existing Real Org",
            slug=DEMO_ORG_SLUG,
            plan="standard",
            status="active",
        )
        db.add(real_org)
        db.commit()
        real_org_id = real_org.id

        with pytest.raises(RuntimeError, match="Conflict"):
            seed_demo(db=db)

        # Verify existing org was NOT modified or wiped
        db.rollback()
        still_there = db.query(Organization).filter(Organization.id == real_org_id).first()
        assert still_there is not None
        assert still_there.name == "Existing Real Org"
        assert still_there.plan == "standard"
    finally:
        db.close()
