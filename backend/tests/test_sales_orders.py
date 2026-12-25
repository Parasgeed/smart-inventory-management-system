import datetime
from decimal import Decimal
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.database.database import get_db
from app.main import app


def _make_admin_ctx(org_id: int = 1, user_id: int = 1) -> AuthContext:
    user = MagicMock()
    user.id = user_id
    user.organization_id = org_id
    org = MagicMock()
    org.id = org_id
    org.name = "Test Org"
    org.slug = "test-org"
    org.status = "active"
    role = MagicMock()
    role.id = 1
    role.name = "admin"
    membership = MagicMock()
    membership.role = role
    membership.organization = org
    membership.status = "active"
    return AuthContext(
        user=user,
        organization=org,
        membership=membership,
        role_name="admin",
        organization_id=org_id,
        role_id=1,
    )


client = TestClient(app)


def test_create_sales_order():
    mock_db = MagicMock()

    mock_customer = MagicMock()
    mock_customer.id = 1
    mock_customer.organization_id = 1

    mock_product = MagicMock()
    mock_product.id = 1
    mock_product.organization_id = 1
    mock_product.cost_price = Decimal("10.00")

    def query_side_effect(model):
        q = MagicMock()
        q.filter.return_value = q
        if getattr(model, "__name__", "") == "Customer":
            q.first.return_value = mock_customer
        else:
            q.first.return_value = mock_product
        return q

    mock_db.query.side_effect = query_side_effect

    def mock_refresh_side_effect(obj):
        obj.id = 1
        obj.status = "DRAFT"
        obj.sale_date = datetime.datetime.now(datetime.timezone.utc)
        obj.user_id = 1
        obj.customer_id = 1
        obj.payment_method = "Credit Card"
        obj.total_amount = Decimal("150.00")
        obj.sales_order_items = []
        obj.packages = []

    mock_db.add.side_effect = lambda obj: None
    mock_db.commit.side_effect = lambda: None
    mock_db.refresh.side_effect = mock_refresh_side_effect

    app.dependency_overrides[get_current_membership] = lambda: _make_admin_ctx()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        payload = {
            "customer_id": 1,
            "payment_method": "Credit Card",
            "items": [
                {
                    "product_id": 1,
                    "quantity": 10,
                    "unit_price": "15.00",
                }
            ],
        }

        response = client.post("/api/v1/sales-orders/", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert float(data["total_amount"]) == 150.0
        assert data["status"] == "DRAFT"
    finally:
        app.dependency_overrides.pop(get_current_membership, None)
        app.dependency_overrides.pop(get_db, None)


def test_pack_order():
    mock_db = MagicMock()

    mock_order = MagicMock()
    mock_order.id = 1
    mock_order.organization_id = 1
    mock_order.status = "DRAFT"

    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query
    mock_query.first.return_value = mock_order

    def mock_refresh_side_effect(obj):
        obj.id = 1
        obj.sales_order_id = 1
        obj.package_number = "PKG-001"
        obj.status = "PACKED"
        obj.created_at = datetime.datetime.now(datetime.timezone.utc)
        obj.shipments = []

    mock_db.add.side_effect = lambda obj: None
    mock_db.commit.side_effect = lambda: None
    mock_db.refresh.side_effect = mock_refresh_side_effect

    app.dependency_overrides[get_current_membership] = lambda: _make_admin_ctx()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.post(
            "/api/v1/sales-orders/1/pack",
            json={"package_number": "PKG-001"},
        )

        assert response.status_code == 200
        assert mock_order.status == "PACKED"
    finally:
        app.dependency_overrides.pop(get_current_membership, None)
        app.dependency_overrides.pop(get_db, None)


def test_ship_package():
    mock_db = MagicMock()

    mock_order_item = MagicMock()
    mock_order_item.product_id = 1
    mock_order_item.quantity = 5

    mock_order = MagicMock()
    mock_order.id = 1
    mock_order.organization_id = 1
    mock_order.status = "PACKED"
    mock_order.sales_order_items = [mock_order_item]

    mock_package = MagicMock()
    mock_package.id = 1
    mock_package.organization_id = 1
    mock_package.status = "PACKED"
    mock_package.sales_order = mock_order

    mock_product = MagicMock()
    mock_product.id = 1
    mock_product.organization_id = 1
    mock_product.quantity = 100

    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query

    def first_side_effect():
        yield mock_package
        yield mock_product

    mock_query.first.side_effect = first_side_effect()
    mock_query.with_for_update.return_value = mock_query

    def mock_refresh_side_effect(obj):
        obj.id = 1
        obj.package_id = 1
        obj.tracking_number = "TRK-001"
        obj.courier = "FedEx"
        obj.shipped_date = datetime.datetime.now(datetime.timezone.utc)

    mock_db.add.side_effect = lambda obj: None
    mock_db.commit.side_effect = lambda: None
    mock_db.refresh.side_effect = mock_refresh_side_effect

    app.dependency_overrides[get_current_membership] = lambda: _make_admin_ctx()
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.post(
            "/api/v1/sales-orders/packages/1/ship",
            json={"tracking_number": "TRK-001", "courier": "FedEx"},
        )

        assert response.status_code == 200
        assert mock_package.status == "SHIPPED"
        assert mock_order.status == "SHIPPED"
        assert mock_product.quantity == 95
    finally:
        app.dependency_overrides.pop(get_current_membership, None)
        app.dependency_overrides.pop(get_db, None)
