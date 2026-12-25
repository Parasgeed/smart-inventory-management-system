"""Comprehensive authentication, RBAC, and multi-tenant isolation tests."""

from datetime import datetime, timezone
from decimal import Decimal
import os
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure JWT_SECRET_KEY is present even if this file is invoked directly.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("ALLOW_DEV_AUTH_LINKS", "true")
os.environ.setdefault("AUTO_INIT_DB", "false")
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-for-automated-qa-suite-min-32-chars",
)

from app.auth.rate_limit import reset_rate_limits
from app.database.database import Base, get_db
from app.main import app
from app.models.notification_model import Notification
from app.models.role_model import Role
from app.models.system_setting_model import SystemSetting
from app.models.user_model import User


def _extract_token_from_url(url: str) -> str:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert "token" in qs and qs["token"][0], f"No token found in URL: {url}"
    return qs["token"][0]


def _seed_roles(db) -> dict[str, int]:
    role_ids: dict[str, int] = {}
    for name, desc in [
        ("owner", "Workspace Owner"),
        ("admin", "Administrator"),
        ("manager", "Manager"),
        ("staff", "Staff"),
        ("user", "Standard User"),
        ("viewer", "Read-Only Viewer"),
    ]:
        role = Role(name=name, description=desc)
        db.add(role)
        db.flush()
        role_ids[name] = role.id
    db.commit()
    return role_ids


@pytest.fixture
def auth_env():
    """Provide an isolated in-memory SQLite DB and FastAPI TestClient per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    roles = _seed_roles(db)
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db
    reset_rate_limits()

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "engine": engine,
            "roles": roles,
        }
    finally:
        reset_rate_limits()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _signup_org(
    client: TestClient,
    org_name: str,
    username: str,
    email: str,
    password: str = "StrongPass123",
    extra: dict | None = None,
    verify: bool = True,
):
    payload = {
        "organization_name": org_name,
        "full_name": f"{username} Full",
        "username": username,
        "email": email,
        "password": password,
    }
    if extra:
        payload.update(extra)
    res = client.post("/api/v1/auth/signup", json=payload)
    if verify and res.status_code == 201 and res.json().get("dev_verification_url"):
        token = _extract_token_from_url(res.json()["dev_verification_url"])
        verify_res = client.post("/api/v1/auth/verify-email", json={"token": token})
        assert verify_res.status_code == 200
    return res


def _mark_email_verified(SessionLocal, email: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email.strip().lower()).first()
        assert user is not None, f"User {email} not found"
        user.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def _login_json(client: TestClient, email: str, password: str = "StrongPass123"):
    return client.post(
        "/api/v1/auth/login/json",
        json={"email": email, "password": password},
    )


def _auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


# ---------------------------------------------------------------------------
# Public Access Guards & Signup / Email Verification
# ---------------------------------------------------------------------------


def test_unauthenticated_register_and_customers_return_401(auth_env):
    client = auth_env["client"]

    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "username": "intruder",
            "email": "intruder@example.com",
            "password": "StrongPass123",
        },
    )
    assert reg_res.status_code == 401

    cust_res = client.get("/api/v1/customers/")
    assert cust_res.status_code == 401


def test_test_cleanup_route_not_mounted_by_default(auth_env):
    client = auth_env["client"]
    if os.getenv("ENABLE_TEST_ROUTES", "false").strip().lower() == "true":
        pytest.skip("ENABLE_TEST_ROUTES is enabled in environment")

    res = client.post("/api/v1/test-cleanup/teardown", json={"product_id": 1})
    assert res.status_code == 404


def test_signup_creates_isolated_org_owner_and_ignores_injected_role_id(auth_env):
    client = auth_env["client"]
    roles = auth_env["roles"]

    res = _signup_org(
        client,
        org_name="Alpha Logistics",
        username="alpha_owner",
        email="owner@alpha.example.com",
        extra={"role_id": roles["viewer"], "role_name": "viewer"},
        verify=False,
    )
    assert res.status_code == 201
    data = res.json()
    assert data["organization_name"] == "Alpha Logistics"
    assert data["organization_slug"] == "alpha-logistics"
    assert data["dev_verification_url"]

    # Must verify email before login (Wave 5 N6)
    token = _extract_token_from_url(data["dev_verification_url"])
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200

    login_res = _login_json(client, "owner@alpha.example.com")
    assert login_res.status_code == 200
    user = login_res.json()["user"]
    assert user["role_name"] == "owner"
    assert user["organization_slug"] == "alpha-logistics"
    assert user["email_verified"] is True


def test_signup_duplicate_email_and_username_case_insensitive_returns_409(auth_env):
    client = auth_env["client"]

    first = _signup_org(client, "Org One", "UniqueOwner", "Owner@One.Example.Com")
    assert first.status_code == 201

    dup_email = _signup_org(client, "Org Two", "other_owner", "owner@one.example.com")
    assert dup_email.status_code == 409

    dup_user = _signup_org(client, "Org Three", "uniqueowner", "fresh@three.example.com")
    assert dup_user.status_code == 409


def test_email_verification_is_single_use(auth_env):
    client = auth_env["client"]

    signup_res = _signup_org(client, "Verify Org", "verify_owner", "verify@org.example.com", verify=False)
    assert signup_res.status_code == 201
    token = _extract_token_from_url(signup_res.json()["dev_verification_url"])

    first = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert first.status_code == 200

    # Reusing the same token must fail.
    second = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert second.status_code == 400

    login_res = _login_json(client, "verify@org.example.com")
    assert login_res.status_code == 200
    assert login_res.json()["user"]["email_verified"] is True


# ---------------------------------------------------------------------------
# Login, Lockout & Inactive User Rejection
# ---------------------------------------------------------------------------


def test_login_form_and_json_unknown_email_and_lockout(auth_env):
    client = auth_env["client"]
    _signup_org(client, "Lockout Org", "lock_owner", "lock@org.example.com")

    # Unknown email -> 401
    unknown = _login_json(client, "missing@org.example.com", "WrongPass123")
    assert unknown.status_code == 401

    # Form login success
    form_ok = client.post(
        "/api/v1/auth/login",
        data={"username": "lock@org.example.com", "password": "StrongPass123"},
    )
    assert form_ok.status_code == 200
    assert "access_token" in form_ok.json()

    # JSON login success
    json_ok = _login_json(client, "lock@org.example.com", "StrongPass123")
    assert json_ok.status_code == 200
    assert "refresh_token" in json_ok.json()

    # 5 failed password attempts trigger 423 lockout on subsequent attempt
    for _ in range(5):
        bad = _login_json(client, "lock@org.example.com", "WrongPassword1")
        assert bad.status_code == 401

    locked = _login_json(client, "lock@org.example.com", "StrongPass123")
    assert locked.status_code == 423


def test_inactive_user_rejected_on_login_and_with_existing_jwt(auth_env):
    client = auth_env["client"]
    SessionLocal = auth_env["SessionLocal"]

    _signup_org(client, "Active Org", "active_owner", "active@org.example.com")
    tokens = _login_json(client, "active@org.example.com").json()
    access = tokens["access_token"]
    user_id = tokens["user"]["id"]

    # Sanity check: active JWT works before deactivation
    assert client.get("/api/v1/auth/me", headers=_auth_headers(access)).status_code == 200

    db = SessionLocal()
    user = db.query(User).filter(User.id == user_id).first()
    user.is_active = False
    db.commit()
    db.close()

    # Existing JWT must be rejected immediately
    assert client.get("/api/v1/auth/me", headers=_auth_headers(access)).status_code == 401
    # Login must be rejected
    assert _login_json(client, "active@org.example.com").status_code == 401


# ---------------------------------------------------------------------------
# Token Rotation, Reuse Detection, Logout & Password Lifecycle
# ---------------------------------------------------------------------------


def test_refresh_rotation_and_reuse_revokes_entire_family(auth_env):
    client = auth_env["client"]
    _signup_org(client, "Refresh Org", "refresh_owner", "refresh@org.example.com")

    login = _login_json(client, "refresh@org.example.com").json()
    rt1 = login["refresh_token"]

    rot = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert rot.status_code == 200
    rt2 = rot.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing revoked rt1 must return 401 and revoke the whole family including rt2
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert reused.status_code == 401

    after_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert after_reuse.status_code == 401


def test_logout_and_logout_all(auth_env):
    client = auth_env["client"]
    _signup_org(client, "Logout Org", "logout_owner", "logout@org.example.com")

    session_a = _login_json(client, "logout@org.example.com").json()
    session_b = _login_json(client, "logout@org.example.com").json()

    # Single logout revokes session A refresh token only
    out_a = client.post("/api/v1/auth/logout", json={"refresh_token": session_a["refresh_token"]})
    assert out_a.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": session_a["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": session_b["refresh_token"]}).status_code == 200

    # Logout-all invalidates all existing access & refresh tokens
    session_c = _login_json(client, "logout@org.example.com").json()
    out_all = client.post("/api/v1/auth/logout-all", headers=_auth_headers(session_c["access_token"]))
    assert out_all.status_code == 200

    assert client.get("/api/v1/auth/me", headers=_auth_headers(session_c["access_token"])).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": session_c["refresh_token"]}).status_code == 401


def test_forgot_and_reset_password_invalidates_existing_tokens(auth_env):
    client = auth_env["client"]
    _signup_org(client, "Reset Org", "reset_owner", "reset@org.example.com")

    login = _login_json(client, "reset@org.example.com").json()
    old_access = login["access_token"]
    old_refresh = login["refresh_token"]

    # Unknown email returns generic 200 (no enumeration)
    unknown_res = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@org.example.com"})
    assert unknown_res.status_code == 200
    assert "dev_reset_url" not in unknown_res.json()

    # Known email returns generic 200 with dev_reset_url in non-prod
    known_res = client.post("/api/v1/auth/forgot-password", json={"email": "reset@org.example.com"})
    assert known_res.status_code == 200
    assert unknown_res.json()["message"] == known_res.json()["message"]
    reset_token = _extract_token_from_url(known_res.json()["dev_reset_url"])

    reset_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass456"},
    )
    assert reset_res.status_code == 200

    # Old access and refresh tokens are invalidated
    assert client.get("/api/v1/auth/me", headers=_auth_headers(old_access)).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    # Old password rejected, new password accepted
    assert _login_json(client, "reset@org.example.com", "StrongPass123").status_code == 401
    assert _login_json(client, "reset@org.example.com", "NewStrongPass456").status_code == 200


def test_change_password_returns_fresh_tokens_and_invalidates_old_tokens(auth_env):
    client = auth_env["client"]
    _signup_org(client, "Change Org", "change_owner", "change@org.example.com")

    old_tokens = _login_json(client, "change@org.example.com").json()
    old_access = old_tokens["access_token"]
    old_refresh = old_tokens["refresh_token"]

    res = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "StrongPass123",
            "new_password": "UpdatedPass789",
        },
        headers=_auth_headers(old_access),
    )
    assert res.status_code == 200
    new_tokens = res.json()
    assert new_tokens["access_token"] != old_access
    assert new_tokens["refresh_token"] != old_refresh

    # Old tokens invalidated
    assert client.get("/api/v1/auth/me", headers=_auth_headers(old_access)).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    # Fresh tokens work
    assert client.get("/api/v1/auth/me", headers=_auth_headers(new_tokens["access_token"])).status_code == 200


# ---------------------------------------------------------------------------
# Invitations, RBAC & User Management Guards
# ---------------------------------------------------------------------------


def test_invitations_reject_owner_pin_org_role_and_revoke_blocks_accept(auth_env):
    client = auth_env["client"]
    roles = auth_env["roles"]

    _signup_org(client, "Invite Org", "inv_owner", "owner@invite.example.com")
    owner_access = _login_json(client, "owner@invite.example.com").json()["access_token"]
    owner_headers = _auth_headers(owner_access)

    # Rejects owner role by name and by id
    bad_name = client.post(
        "/api/v1/auth/invitations",
        json={"email": "newowner@invite.example.com", "role_name": "owner"},
        headers=owner_headers,
    )
    assert bad_name.status_code == 422

    bad_id = client.post(
        "/api/v1/auth/invitations",
        json={"email": "newowner@invite.example.com", "role_id": roles["owner"]},
        headers=owner_headers,
    )
    assert bad_id.status_code == 400

    # Valid staff invitation
    inv_res = client.post(
        "/api/v1/auth/invitations",
        json={"email": "staff@invite.example.com", "role_name": "staff"},
        headers=owner_headers,
    )
    assert inv_res.status_code == 201
    inv_token = _extract_token_from_url(inv_res.json()["dev_invite_url"])
    inv_org_id = inv_res.json()["organization_id"]

    # Accept tries to inject org/role — ignored by schema and pinned to invite
    acc_res = client.post(
        "/api/v1/auth/invitations/accept",
        json={
            "token": inv_token,
            "username": "invited_staff",
            "full_name": "Invited Staff",
            "password": "StrongPass123",
            "role_name": "owner",
            "role_id": roles["owner"],
            "organization_id": 999,
        },
    )
    assert acc_res.status_code == 201
    assert acc_res.json()["organization_id"] == inv_org_id
    assert acc_res.json()["role_name"] == "staff"

    # Revoke stops acceptance
    inv2_res = client.post(
        "/api/v1/auth/invitations",
        json={"email": "revoked@invite.example.com", "role_name": "user"},
        headers=owner_headers,
    )
    assert inv2_res.status_code == 201
    inv2_id = inv2_res.json()["id"]
    inv2_token = _extract_token_from_url(inv2_res.json()["dev_invite_url"])

    rev_res = client.delete(f"/api/v1/auth/invitations/{inv2_id}", headers=owner_headers)
    assert rev_res.status_code == 200

    acc2_res = client.post(
        "/api/v1/auth/invitations/accept",
        json={
            "token": inv2_token,
            "username": "revoked_user",
            "full_name": "Revoked User",
            "password": "StrongPass123",
        },
    )
    assert acc2_res.status_code == 400


def test_staff_and_user_roles_get_403_on_admin_endpoints(auth_env):
    client = auth_env["client"]
    _signup_org(client, "RBAC Org", "rbac_owner", "owner@rbac.example.com")
    owner_access = _login_json(client, "owner@rbac.example.com").json()["access_token"]
    owner_headers = _auth_headers(owner_access)

    for role_name in ("staff", "user"):
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "username": f"member_{role_name}",
                "email": f"{role_name}@rbac.example.com",
                "full_name": f"Member {role_name}",
                "password": "StrongPass123",
                "role_name": role_name,
            },
            headers=owner_headers,
        )
        assert reg.status_code == 201
        _mark_email_verified(auth_env["SessionLocal"], f"{role_name}@rbac.example.com")

        member_access = _login_json(client, f"{role_name}@rbac.example.com").json()["access_token"]
        member_headers = _auth_headers(member_access)

        for path in (
            "/api/v1/settings/",
            "/api/v1/auth/users",
            "/api/v1/auth/invitations",
            "/api/v1/auth/audit-logs",
        ):
            res = client.get(path, headers=member_headers)
            assert res.status_code == 403, f"Expected 403 for {role_name} on {path}, got {res.status_code}"


def test_user_update_delete_guards_self_last_owner_and_cross_org_404(auth_env):
    client = auth_env["client"]
    roles = auth_env["roles"]

    _signup_org(client, "Guard Org A", "guard_a", "owner@guarda.example.com")
    _signup_org(client, "Guard Org B", "guard_b", "owner@guardb.example.com")

    login_a = _login_json(client, "owner@guarda.example.com").json()
    headers_a = _auth_headers(login_a["access_token"])
    owner_a_id = login_a["user"]["id"]

    login_b = _login_json(client, "owner@guardb.example.com").json()
    owner_b_id = login_b["user"]["id"]

    # Self-demotion blocked
    self_demote = client.put(
        f"/api/v1/auth/users/{owner_a_id}",
        json={"role_id": roles["staff"]},
        headers=headers_a,
    )
    assert self_demote.status_code == 400

    # Self-deactivation blocked via PUT and DELETE
    self_deactivate_put = client.put(
        f"/api/v1/auth/users/{owner_a_id}",
        json={"is_active": False},
        headers=headers_a,
    )
    assert self_deactivate_put.status_code == 400

    self_deactivate_del = client.delete(
        f"/api/v1/auth/users/{owner_a_id}",
        headers=headers_a,
    )
    assert self_deactivate_del.status_code == 400

    # Add an admin to Org A; admin cannot demote/deactivate the last owner
    admin_reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "admin_a",
            "email": "admin@guarda.example.com",
            "full_name": "Admin A",
            "password": "StrongPass123",
            "role_name": "admin",
        },
        headers=headers_a,
    )
    assert admin_reg.status_code == 201
    _mark_email_verified(auth_env["SessionLocal"], "admin@guarda.example.com")
    admin_a_headers = _auth_headers(_login_json(client, "admin@guarda.example.com").json()["access_token"])

    admin_demote_owner = client.put(
        f"/api/v1/auth/users/{owner_a_id}",
        json={"role_id": roles["staff"]},
        headers=admin_a_headers,
    )
    assert admin_demote_owner.status_code == 403

    # Add a second owner directly via DB to test last-owner guard with owner actor
    SessionLocal = auth_env["SessionLocal"]
    from app.auth.security import hash_password
    from app.models.membership_model import Membership

    db = SessionLocal()
    second_owner = User(
        username="owner2_a",
        email="owner2@guarda.example.com",
        full_name="Owner Two",
        password_hash=hash_password("StrongPass123"),
        role_id=roles["owner"],
        organization_id=login_a["user"]["organization_id"],
        is_active=True,
    )
    db.add(second_owner)
    db.flush()
    db.add(
        Membership(
            user_id=second_owner.id,
            organization_id=login_a["user"]["organization_id"],
            role_id=roles["owner"],
            status="active",
        )
    )
    db.commit()
    second_owner_id = second_owner.id
    db.close()

    # Demoting second owner succeeds when 2 owners exist
    demote_ok = client.put(
        f"/api/v1/auth/users/{second_owner_id}",
        json={"role_id": roles["admin"]},
        headers=headers_a,
    )
    assert demote_ok.status_code == 200

    # Cross-org PUT and DELETE return 404
    cross_put = client.put(
        f"/api/v1/auth/users/{owner_b_id}",
        json={"full_name": "Hacked"},
        headers=headers_a,
    )
    assert cross_put.status_code == 404

    cross_del = client.delete(
        f"/api/v1/auth/users/{owner_b_id}",
        headers=headers_a,
    )
    assert cross_del.status_code == 404


# ---------------------------------------------------------------------------
# Cross-Tenant Isolation (IDOR) Tests Across Domain Modules
# ---------------------------------------------------------------------------


def test_cross_tenant_isolation_org_a_vs_org_b(auth_env):
    client = auth_env["client"]
    SessionLocal = auth_env["SessionLocal"]

    _signup_org(client, "Tenant Alpha", "tenant_a", "a@tenant.example.com")
    _signup_org(client, "Tenant Beta", "tenant_b", "b@tenant.example.com")

    login_a = _login_json(client, "a@tenant.example.com").json()
    login_b = _login_json(client, "b@tenant.example.com").json()
    headers_a = _auth_headers(login_a["access_token"])
    headers_b = _auth_headers(login_b["access_token"])
    org_a_id = login_a["user"]["organization_id"]
    user_a_id = login_a["user"]["id"]

    # Seed Org A settings and notification directly
    db = SessionLocal()
    db.add(SystemSetting(organization_id=org_a_id, key="currency", value="USD"))
    db.add(SystemSetting(organization_id=org_a_id, key="secret_key", value="alpha-secret"))
    notif_a = Notification(
        organization_id=org_a_id,
        user_id=user_a_id,
        title="Alpha Alert",
        message="Confidential Alpha Notification",
        type="INFO",
        is_read=False,
    )
    db.add(notif_a)
    db.commit()
    db.refresh(notif_a)
    notif_a_id = notif_a.id
    db.close()

    # Org A creates Category, Supplier, Product, Customer, Purchase, Sales Order, Invoice
    cat_a = client.post("/api/v1/categories/", json={"name": "Alpha Widgets"}, headers=headers_a)
    assert cat_a.status_code == 200
    cat_a_id = cat_a.json()["id"]

    sup_a = client.post(
        "/api/v1/suppliers/",
        json={"name": "Alpha Supply", "email": "sup@alpha.example.com", "phone": "1112223333"},
        headers=headers_a,
    )
    assert sup_a.status_code == 200
    sup_a_id = sup_a.json()["id"]

    prod_a = client.post(
        "/api/v1/products/",
        json={
            "name": "Alpha Secret Gadget",
            "sku": "ALPHA-001",
            "quantity": 50,
            "cost_price": "10.00",
            "selling_price": "25.00",
            "reorder_level": 5,
            "supplier_id": sup_a_id,
            "category_id": cat_a_id,
        },
        headers=headers_a,
    )
    assert prod_a.status_code == 200
    prod_a_id = prod_a.json()["id"]

    cust_a = client.post(
        "/api/v1/customers/",
        json={"name": "Alpha Customer", "email": "cust@alpha.example.com", "phone": "9998887777"},
        headers=headers_a,
    )
    assert cust_a.status_code == 201
    cust_a_id = cust_a.json()["id"]

    po_a = client.post(
        "/api/v1/purchases/",
        json={
            "po_number": "PO-ALPHA-001",
            "supplier_id": sup_a_id,
            "order_date": datetime.now(timezone.utc).isoformat(),
            "tax_rate": 0,
            "discount_rate": 0,
            "shipping_charges": 0,
            "items": [{"product_id": prod_a_id, "ordered_quantity": 5, "unit_price": 10.0}],
        },
        headers=headers_a,
    )
    assert po_a.status_code == 200
    po_a_id = po_a.json()["id"]

    so_a = client.post(
        "/api/v1/sales-orders/",
        json={
            "customer_id": cust_a_id,
            "payment_method": "Card",
            "items": [{"product_id": prod_a_id, "quantity": 2, "unit_price": "25.00"}],
        },
        headers=headers_a,
    )
    assert so_a.status_code == 200
    so_a_id = so_a.json()["id"]

    pkg_a = client.post(
        f"/api/v1/sales-orders/{so_a_id}/pack",
        json={"package_number": "PKG-ALPHA-001"},
        headers=headers_a,
    )
    assert pkg_a.status_code == 200
    pkg_a_id = pkg_a.json()["id"]

    ship_a = client.post(
        f"/api/v1/sales-orders/packages/{pkg_a_id}/ship",
        json={"tracking_number": "TRK-ALPHA-001", "courier": "FedEx"},
        headers=headers_a,
    )
    assert ship_a.status_code == 200

    inv_a = client.post(
        "/api/v1/invoices/",
        json={"sales_order_id": so_a_id},
        headers=headers_a,
    )
    assert inv_a.status_code == 200
    inv_a_id = inv_a.json()["id"]

    # Org B list endpoints must return empty lists
    for list_path in (
        "/api/v1/products/",
        "/api/v1/categories/",
        "/api/v1/suppliers/",
        "/api/v1/purchases/",
        "/api/v1/sales-orders/",
        "/api/v1/invoices/",
        "/api/v1/notifications/",
    ):
        res = client.get(list_path, headers=headers_b)
        assert res.status_code == 200, f"Unexpected status {res.status_code} on {list_path}"
        assert res.json() == [], f"Cross-tenant leak on {list_path}: {res.json()}"

    cust_list_b = client.get("/api/v1/customers/", headers=headers_b)
    assert cust_list_b.status_code == 200
    assert cust_list_b.json()["items"] == []

    # Org B direct ID access (IDOR) must return 404
    for detail_path in (
        f"/api/v1/products/{prod_a_id}",
        f"/api/v1/categories/{cat_a_id}",
        f"/api/v1/suppliers/{sup_a_id}",
        f"/api/v1/customers/{cust_a_id}",
        f"/api/v1/purchases/{po_a_id}",
        f"/api/v1/sales-orders/{so_a_id}",
        f"/api/v1/invoices/{inv_a_id}",
    ):
        res = client.get(detail_path, headers=headers_b)
        assert res.status_code == 404, f"Expected 404 on {detail_path}, got {res.status_code}"

    # Org B cannot mark Org A notification as read
    assert client.put(f"/api/v1/notifications/{notif_a_id}/read", headers=headers_b).status_code == 404

    # Org B dashboard summary reflects only Org B (all zeros)
    dash_b = client.get("/api/v1/dashboard/summary", headers=headers_b)
    assert dash_b.status_code == 200
    summary_b = dash_b.json()
    assert summary_b["total_products"] == 0
    assert summary_b["total_suppliers"] == 0
    assert summary_b["total_categories"] == 0
    assert Decimal(str(summary_b["total_inventory_value"])) == Decimal("0")
    assert summary_b["today_sales_count"] == 0

    # Org B global search must not return Org A records
    search_b = client.get("/api/v1/search?q=Alpha", headers=headers_b)
    assert search_b.status_code == 200
    assert search_b.json()["results"] == []

    # Org B public settings reflect Tenant Beta, not Tenant Alpha
    settings_b = client.get("/api/v1/settings/public", headers=headers_b)
    assert settings_b.status_code == 200
    assert settings_b.json()["org_name"] == "Tenant Beta"
    assert "currency" not in settings_b.json()
    assert "secret_key" not in settings_b.json()

    # Cross-org FK reference when Org B creates a product pointing to Org A category/supplier
    cross_prod = client.post(
        "/api/v1/products/",
        json={
            "name": "Cross Ref Product",
            "sku": "BETA-CROSS-1",
            "quantity": 1,
            "cost_price": "5.00",
            "selling_price": "10.00",
            "reorder_level": 1,
            "supplier_id": sup_a_id,
            "category_id": cat_a_id,
        },
        headers=headers_b,
    )
    assert cross_prod.status_code == 404


# ---------------------------------------------------------------------------
# Wave 5 Security Hardening Regression Tests
# ---------------------------------------------------------------------------


def test_unverified_login_returns_403(auth_env):
    """N6: Users whose email is unverified must receive 403 on login."""
    client = auth_env["client"]
    signup = _signup_org(
        client,
        org_name="Unverified Co",
        username="unverified_u",
        email="unverified@example.com",
        verify=False,
    )
    assert signup.status_code == 201

    login_res = _login_json(client, "unverified@example.com")
    assert login_res.status_code == 403
    assert "verif" in login_res.json()["detail"].lower()


def test_existing_user_accept_invite_requires_valid_password(auth_env):
    """N13: Existing user accepting an invitation must prove account password."""
    client = auth_env["client"]
    _signup_org(client, "Origin Org", "origin_u", "existing@example.com", password="StrongPass123")
    _signup_org(client, "Target Org", "target_owner", "owner@target.example.com", password="StrongPass123")

    target_headers = _auth_headers(_login_json(client, "owner@target.example.com").json()["access_token"])
    inv_res = client.post(
        "/api/v1/auth/invitations",
        json={"email": "existing@example.com", "role_name": "staff"},
        headers=target_headers,
    )
    assert inv_res.status_code == 201
    inv_token = _extract_token_from_url(inv_res.json()["dev_invite_url"])

    # Missing password -> 401
    no_pwd = client.post("/api/v1/auth/invitations/accept", json={"token": inv_token})
    assert no_pwd.status_code == 401

    # Wrong password -> 401
    bad_pwd = client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": inv_token, "password": "WrongPassword999"},
    )
    assert bad_pwd.status_code == 401

    # Correct password -> 201
    ok = client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": inv_token, "password": "StrongPass123"},
    )
    assert ok.status_code == 201
    assert ok.json()["role_name"] == "staff"


def test_shared_user_deactivated_in_org_a_retains_org_b_session_and_blocks_full_name_edit(auth_env):
    """N1: Deactivating a shared user in Org A preserves Org B session; Org A cannot edit full_name."""
    from app.auth.auth import create_access_token

    client = auth_env["client"]
    SessionLocal = auth_env["SessionLocal"]

    _signup_org(client, "Shared Org A", "owner_shared_a", "ownera@shared.example.com")
    _signup_org(client, "Shared Org B", "owner_shared_b", "ownerb@shared.example.com")

    login_a = _login_json(client, "ownera@shared.example.com").json()
    login_b = _login_json(client, "ownerb@shared.example.com").json()
    headers_a = _auth_headers(login_a["access_token"])
    headers_b = _auth_headers(login_b["access_token"])
    org_a_id = login_a["user"]["organization_id"]
    org_b_id = login_b["user"]["organization_id"]

    # Register shared user inside Org A and verify
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "shared_member",
            "email": "shared@shared.example.com",
            "full_name": "Original Shared Name",
            "password": "StrongPass123",
            "role_name": "staff",
        },
        headers=headers_a,
    )
    assert reg.status_code == 201
    shared_user_id = reg.json()["user_id"]
    _mark_email_verified(SessionLocal, "shared@shared.example.com")

    # Invite shared user into Org B and accept with valid password
    inv_b = client.post(
        "/api/v1/auth/invitations",
        json={"email": "shared@shared.example.com", "role_name": "staff"},
        headers=headers_b,
    )
    assert inv_b.status_code == 201
    inv_b_token = _extract_token_from_url(inv_b.json()["dev_invite_url"])
    acc_b = client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": inv_b_token, "password": "StrongPass123"},
    )
    assert acc_b.status_code == 201

    # Org A admin cannot overwrite shared user's global full_name
    edit_name = client.put(
        f"/api/v1/auth/users/{shared_user_id}",
        json={"full_name": "Hijacked Name"},
        headers=headers_a,
    )
    assert edit_name.status_code == 403

    # Mint active session JWTs for both Org A and Org B
    shared_a_jwt = create_access_token(
        data={"sub": "shared@shared.example.com", "user_id": shared_user_id, "org_id": org_a_id, "token_version": 0}
    )
    shared_b_jwt = create_access_token(
        data={"sub": "shared@shared.example.com", "user_id": shared_user_id, "org_id": org_b_id, "token_version": 0}
    )
    assert client.get("/api/v1/auth/me", headers=_auth_headers(shared_a_jwt)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=_auth_headers(shared_b_jwt)).status_code == 200

    # Deactivate in Org A only
    deact = client.put(
        f"/api/v1/auth/users/{shared_user_id}",
        json={"is_active": False},
        headers=headers_a,
    )
    assert deact.status_code == 200

    # Org A membership rejected (403); Org B session remains active (200)
    assert client.get("/api/v1/auth/me", headers=_auth_headers(shared_a_jwt)).status_code == 403
    me_b = client.get("/api/v1/auth/me", headers=_auth_headers(shared_b_jwt))
    assert me_b.status_code == 200
    assert me_b.json()["full_name"] == "Original Shared Name"
    assert me_b.json()["organization_id"] == org_b_id


def test_viewer_role_receives_403_on_mutating_and_financial_endpoints(auth_env):
    """N4: Viewer role must be denied mutating & financial endpoints with 403."""
    client = auth_env["client"]
    SessionLocal = auth_env["SessionLocal"]

    _signup_org(client, "Viewer Org", "viewer_owner", "owner@viewer.example.com")
    owner_headers = _auth_headers(_login_json(client, "owner@viewer.example.com").json()["access_token"])

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "username": "readonly_viewer",
            "email": "viewer@viewer.example.com",
            "full_name": "Read Only",
            "password": "StrongPass123",
            "role_name": "viewer",
        },
        headers=owner_headers,
    )
    assert reg.status_code == 201
    _mark_email_verified(SessionLocal, "viewer@viewer.example.com")
    viewer_headers = _auth_headers(_login_json(client, "viewer@viewer.example.com").json()["access_token"])

    denied_requests = [
        ("POST", "/api/v1/customers/", {"name": "New Cust", "email": "c@example.com", "phone": "1234567890"}),
        ("POST", "/api/v1/sales-orders/", {"customer_id": 1, "payment_method": "Card", "items": [{"product_id": 1, "quantity": 1, "unit_price": "10.00"}]}),
        ("POST", "/api/v1/invoices/", {"sales_order_id": 1}),
        ("POST", "/api/v1/purchase-returns/", {"purchase_id": 1, "items": [{"product_id": 1, "quantity": 1, "refund_amount": "10.00"}]}),
        ("POST", "/api/v1/sales-returns/", {"sales_order_id": 1, "items": [{"product_id": 1, "quantity": 1, "refund_amount": "10.00"}]}),
        ("POST", "/api/v1/payments/razorpay/create-order", {"invoice_id": 1, "amount": "10.00"}),
    ]
    for method, path, body in denied_requests:
        res = client.request(method, path, json=body, headers=viewer_headers)
        assert res.status_code == 403, f"Expected 403 for viewer on {method} {path}, got {res.status_code}: {res.text}"


def test_csv_report_export_neutralizes_formula_prefixes(auth_env):
    """N8: CSV exports must prefix formula characters (=, +, -, @) with a single quote."""
    client = auth_env["client"]
    _signup_org(client, "CSV Org", "csv_owner", "csv@example.com")
    headers = _auth_headers(_login_json(client, "csv@example.com").json()["access_token"])

    cat = client.post("/api/v1/categories/", json={"name": "CSV Cat"}, headers=headers)
    assert cat.status_code == 200
    sup = client.post(
        "/api/v1/suppliers/",
        json={"name": "+Supplier", "email": "sup@csv.example.com", "phone": "5551234567"},
        headers=headers,
    )
    assert sup.status_code == 200
    prod = client.post(
        "/api/v1/products/",
        json={
            "name": "=SUM(1,1)",
            "sku": "@SKU-INJECT",
            "quantity": 5,
            "cost_price": "10.00",
            "selling_price": "20.00",
            "reorder_level": 1,
            "supplier_id": sup.json()["id"],
            "category_id": cat.json()["id"],
        },
        headers=headers,
    )
    assert prod.status_code == 200

    res = client.get("/api/v1/reports/inventory/export", headers=headers)
    assert res.status_code == 200
    csv_text = res.text
    assert "'=SUM(1,1)" in csv_text
    assert "'@SKU-INJECT" in csv_text
    assert "'+Supplier" in csv_text


def test_jwt_missing_token_version_returns_401(auth_env):
    """N10: Access JWT omitting token_version claim must be rejected with 401."""
    from datetime import timedelta
    import uuid
    from jose import jwt
    from app.auth import auth as auth_mod

    client = auth_env["client"]
    _signup_org(client, "JWT Ver Org", "jwtver_owner", "jwtver@example.com")
    login = _login_json(client, "jwtver@example.com").json()
    user_id = login["user"]["id"]
    org_id = login["user"]["organization_id"]

    now = datetime.now(timezone.utc)
    forged_no_version = jwt.encode(
        {
            "sub": "jwtver@example.com",
            "user_id": user_id,
            "org_id": org_id,
            "type": "access",
            "jti": uuid.uuid4().hex,
            "iat": int(now.timestamp()),
            "exp": now + timedelta(minutes=15),
        },
        auth_mod.SECRET_KEY,
        algorithm=auth_mod.ALGORITHM,
    )

    res = client.get("/api/v1/auth/me", headers=_auth_headers(forged_no_version))
    assert res.status_code == 401


def test_dev_link_suppressed_when_allow_dev_auth_links_false(auth_env, monkeypatch):
    """N3: dev_verification_url and dev_reset_url must be omitted when ALLOW_DEV_AUTH_LINKS=false."""
    client = auth_env["client"]
    monkeypatch.setenv("ALLOW_DEV_AUTH_LINKS", "false")

    signup_res = _signup_org(
        client,
        org_name="NoDevLink Org",
        username="nodev_owner",
        email="nodev@example.com",
        verify=False,
    )
    assert signup_res.status_code == 201
    assert "dev_verification_url" not in signup_res.json()

    _mark_email_verified(auth_env["SessionLocal"], "nodev@example.com")
    forgot_res = client.post("/api/v1/auth/forgot-password", json={"email": "nodev@example.com"})
    assert forgot_res.status_code == 200
    assert "dev_reset_url" not in forgot_res.json()


def test_settings_bounds_validation(auth_env):
    """N12: Settings PUT must enforce key count, key length, and value length bounds."""
    client = auth_env["client"]
    _signup_org(client, "Settings Org", "settings_owner", "settings@example.com")
    headers = _auth_headers(_login_json(client, "settings@example.com").json()["access_token"])

    # Valid update succeeds
    ok = client.put("/api/v1/settings/", json={"settings": {"currency": "USD"}}, headers=headers)
    assert ok.status_code == 200
    assert ok.json()["currency"] == "USD"

    # Too many keys (> 50)
    too_many = {f"k{i}": "v" for i in range(51)}
    assert client.put("/api/v1/settings/", json={"settings": too_many}, headers=headers).status_code == 422

    # Key too long (> 100 chars)
    assert client.put("/api/v1/settings/", json={"settings": {"k" * 101: "v"}}, headers=headers).status_code == 422

    # Value too long (> 1024 chars)
    assert client.put("/api/v1/settings/", json={"settings": {"note": "x" * 1025}}, headers=headers).status_code == 422

    # Blank key
    assert client.put("/api/v1/settings/", json={"settings": {"   ": "v"}}, headers=headers).status_code == 422
