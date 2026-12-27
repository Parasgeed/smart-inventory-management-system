"""Transactional, idempotent synthetic demo data seeder for NovaMart Retail.

Seeds an isolated read-only demo tenant (`novamart-demo`, plan="demo") with
6 months (180 days) of realistic Indian retail data in INR (₹), fully
reconciled inventory logs, invoices/payments, returns, notifications, and
continuous daily sales history suitable for CatBoost V3 forecasting.

Usage:
    python seed_demo.py             # Idempotent seed (no-op if already seeded)
    python seed_demo.py --refresh   # Atomically wipe & re-seed ONLY demo org rows

Safety guarantees:
    - Never hardcodes a demo password (uses secrets.token_urlsafe(32)).
    - Aborts with RuntimeError if `novamart-demo` slug belongs to a non-demo org.
    - Aborts with RuntimeError if demo user email/username belongs to another org
      or holds a role other than `viewer`.
    - `--refresh` deletes strictly WHERE organization_id == demo_org.id in
      FK-safe child-to-parent order, never touching any other organization.
    - Single database transaction for all demo writes; rolls back on any error.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import secrets
import sys
from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from dotenv import load_dotenv
from sqlalchemy import func
from sqlalchemy.orm import Session

# Ensure backend directory is on sys.path when executed as a standalone script
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

load_dotenv()

import app.models  # noqa: F401 - ensure all SQLAlchemy models are registered
from app.auth.security import hash_password
from app.database.database import SessionLocal
from app.models.audit_log_model import AuditLog
from app.models.category_model import Category
from app.models.customer_model import Customer
from app.models.inventory_log_model import InventoryLog
from app.models.invoice_model import Invoice, InvoiceItem
from app.models.membership_model import Membership
from app.models.notification_model import Notification
from app.models.organization_model import Organization
from app.models.package_model import Package
from app.models.payment_model import Payment
from app.models.product_model import Product
from app.models.purchase_item_model import PurchaseItem
from app.models.purchase_model import Purchase
from app.models.purchase_return_model import PurchaseReturn, PurchaseReturnItem
from app.models.refresh_token_model import RefreshToken
from app.models.role_model import Role
from app.models.sales_order_item_model import SalesOrderItem
from app.models.sales_order_model import SalesOrder
from app.models.sales_return_model import SalesReturn, SalesReturnItem
from app.models.shipment_model import Shipment
from app.models.supplier_model import Supplier
from app.models.system_setting_model import SystemSetting
from app.models.user_model import User
from init_db import seed_roles

# ---------------------------------------------------------------------------
# Reserved demo tenant identifiers
# ---------------------------------------------------------------------------
DEMO_ORG_SLUG = "novamart-demo"
DEMO_ORG_NAME = "NovaMart Retail"
DEMO_ORG_PLAN = "demo"
DEMO_USER_EMAIL = "demo.novamart@example.com"
DEMO_USER_USERNAME = "demo_novamart"
DEMO_USER_FULL_NAME = "NovaMart Demo Viewer"
DEMO_ROLE_NAME = "viewer"

RNG_SEED = 20261227
HISTORY_DAYS = 180
TAX_RATE_PCT = Decimal("18.00")

# Minimum marker thresholds for idempotency detection
MIN_CATEGORIES = 8
MIN_PRODUCTS = 60
MIN_SUPPLIERS = 10
MIN_CUSTOMERS = 30
MIN_PURCHASES = 150
MIN_SALES_ORDERS = 500
MIN_SETTINGS = 6
MIN_NOTIFICATIONS = 1

REQUIRED_SETTINGS: list[tuple[str, str, str]] = [
    ("org_name", DEMO_ORG_NAME, "Workspace display name"),
    ("currency", "INR", "ISO currency code"),
    ("currency_symbol", "₹", "Currency display symbol"),
    ("default_tax_rate", "18", "Default GST tax rate percentage"),
    ("timezone", "Asia/Kolkata", "Default workspace timezone"),
    ("date_format", "DD/MM/YYYY", "Default display date format"),
]

# ---------------------------------------------------------------------------
# Reference seed catalogs (deterministic, realistic fictional Indian retail)
# ---------------------------------------------------------------------------
CATEGORIES_DATA: list[tuple[str, str, str]] = [
    ("ELC", "Electronics", "Consumer electronics, accessories, and smart gadgets"),
    ("HMK", "Home & Kitchen", "Cookware, appliances, and everyday home essentials"),
    ("GRC", "Groceries & Staples", "Grains, oils, pulses, and pantry staples"),
    ("PRC", "Personal Care", "Skincare, haircare, and daily hygiene products"),
    ("APR", "Apparel", "Casual clothing, footwear, and seasonal wear"),
    ("STN", "Stationery & Office", "Notebooks, writing instruments, and desk supplies"),
    ("HLW", "Health & Wellness", "Vitamins, nutrition, and fitness accessories"),
    ("BEV", "Beverages", "Tea, coffee, juices, and ready-to-drink beverages"),
]

SUPPLIERS_DATA: list[dict[str, str]] = [
    {
        "name": "Deccan Tech Distributors Pvt. Ltd.",
        "email": "orders.deccantech@example.com",
        "phone": "9820110001",
        "gst_number": "27AABCD1001F1Z5",
        "address": "Plot 14, MIDC Andheri East, Mumbai, Maharashtra 400093",
    },
    {
        "name": "Narmada Homeware Supply Co.",
        "email": "sales.narmadahome@example.com",
        "phone": "9820110002",
        "gst_number": "24AABCN1002G1Z2",
        "address": "42 GIDC Vatva Industrial Area, Ahmedabad, Gujarat 382445",
    },
    {
        "name": "Kaveri Agro & Foods LLP",
        "email": "dispatch.kaveriagro@example.com",
        "phone": "9820110003",
        "gst_number": "29AABCK1003H1Z8",
        "address": "88 APMC Yard, Yeshwanthpur, Bengaluru, Karnataka 560022",
    },
    {
        "name": "Sahyadri Wellness & Care Pvt. Ltd.",
        "email": "supply.sahyadricare@example.com",
        "phone": "9820110004",
        "gst_number": "27AABCS1004J1Z1",
        "address": "19 Hinjewadi Phase 2, Pune, Maharashtra 411057",
    },
    {
        "name": "Malabar Looms Apparel House",
        "email": "wholesale.malabarlooms@example.com",
        "phone": "9820110005",
        "gst_number": "32AABCM1005K1Z4",
        "address": "105 Marine Drive Commercial Complex, Kochi, Kerala 682031",
    },
    {
        "name": "Indus Paper & Stationery Exports",
        "email": "trade.induspaper@example.com",
        "phone": "9820110006",
        "gst_number": "07AABCI1006L1Z9",
        "address": "7 Okhla Industrial Estate Phase 3, New Delhi 110020",
    },
    {
        "name": "Vindhya Nutraceuticals Pvt. Ltd.",
        "email": "orders.vindhyanutra@example.com",
        "phone": "9820110007",
        "gst_number": "23AABCV1007M1Z3",
        "address": "33 Pithampur Sector 1, Indore, Madhya Pradesh 454775",
    },
    {
        "name": "Nilgiri Estate Beverages Co.",
        "email": "b2b.nilgiribev@example.com",
        "phone": "9820110008",
        "gst_number": "33AABCN1008N1Z6",
        "address": "56 Peelamedu Industrial Hub, Coimbatore, Tamil Nadu 641004",
    },
    {
        "name": "Godavari General Merchandisers",
        "email": "accounts.godavarigm@example.com",
        "phone": "9820110009",
        "gst_number": "36AABCG1009P1Z0",
        "address": "12 Uppal Logistics Park, Hyderabad, Telangana 500039",
    },
    {
        "name": "Aravalli Prime Logistics LLP",
        "email": "ops.aravalliprime@example.com",
        "phone": "9820110010",
        "gst_number": "08AABCA1010Q1Z7",
        "address": "91 Vishwakarma Industrial Area, Jaipur, Rajasthan 302013",
    },
]

CUSTOMERS_DATA: list[dict[str, str]] = [
    ("Aarav Sharma", "Sharma Retail Mart", "Mumbai", "Maharashtra", "400001"),
    ("Priya Nair", "Nair Convenience", "Kochi", "Kerala", "682016"),
    ("Rohan Verma", "Verma Superstore", "New Delhi", "Delhi", "110001"),
    ("Ananya Iyer", "Iyer Fresh Foods", "Chennai", "Tamil Nadu", "600001"),
    ("Vikram Reddy", "Reddy Bazaar", "Hyderabad", "Telangana", "500001"),
    ("Sneha Kulkarni", "Kulkarni Daily Needs", "Pune", "Maharashtra", "411001"),
    ("Arjun Patel", "Patel Corner Shop", "Ahmedabad", "Gujarat", "380001"),
    ("Meera Joshi", "Joshi Home Hub", "Jaipur", "Rajasthan", "302001"),
    ("Karan Mehta", "Mehta Traders", "Surat", "Gujarat", "395001"),
    ("Divya Menon", "Menon Provision Store", "Thiruvananthapuram", "Kerala", "695001"),
    ("Siddharth Rao", "Rao Electronics Plaza", "Bengaluru", "Karnataka", "560001"),
    ("Neha Gupta", "Gupta Enterprises", "Lucknow", "Uttar Pradesh", "226001"),
    ("Aditya Deshmukh", "Deshmukh Mart", "Nagpur", "Maharashtra", "440001"),
    ("Kavya Krishnan", "Krishnan Organics", "Coimbatore", "Tamil Nadu", "641001"),
    ("Rahul Chatterjee", "Chatterjee Emporium", "Kolkata", "West Bengal", "700001"),
    ("Pooja Malhotra", "Malhotra Lifestyle", "Chandigarh", "Chandigarh", "160001"),
    ("Nikhil Kapoor", "Kapoor General Store", "Noida", "Uttar Pradesh", "201301"),
    ("Ritu Bansal", "Bansal Family Mart", "Gurgaon", "Haryana", "122001"),
    ("Manish Tiwari", "Tiwari Kirana & Co.", "Indore", "Madhya Pradesh", "452001"),
    ("Shruti Saxena", "Saxena Office Supplies", "Bhopal", "Madhya Pradesh", "462001"),
    ("Deepak Joshi", "Joshi Mega Store", "Dehradun", "Uttarakhand", "248001"),
    ("Tanvi Bhat", "Bhat Pantry Hub", "Mangaluru", "Karnataka", "575001"),
    ("Gaurav Mishra", "Mishra Value Mart", "Kanpur", "Uttar Pradesh", "208001"),
    ("Ishita Roy", "Roy Urban Essentials", "Guwahati", "Assam", "781001"),
    ("Harshvardhan Singh", "Singh Retail House", "Udaipur", "Rajasthan", "313001"),
    ("Swati Kulkarni", "Swati Care Store", "Nashik", "Maharashtra", "422001"),
    ("Varun Shetty", "Shetty Hyperlocal", "Mysuru", "Karnataka", "570001"),
    ("Nandini Subramanian", "Subramanian Mart", "Madurai", "Tamil Nadu", "625001"),
    ("Abhishek Yadav", "Yadav Wholesale Hub", "Patna", "Bihar", "800001"),
    ("Aishwarya Pawar", "Pawar Express Retail", "Thane", "Maharashtra", "400601"),
]

# 60 products across 8 categories (8, 8, 8, 8, 7, 7, 7, 7 = 60)
# Tuple: (cat_code, name, cost_inr, sell_inr, reorder_level, supplier_idx)
PRODUCTS_CATALOG: list[tuple[str, str, float, float, int, int]] = [
    # ELC - Electronics (8)
    ("ELC", "Wireless Optical Mouse M20", 340.00, 599.00, 15, 0),
    ("ELC", "USB-C Fast Charging Cable 1.5m", 145.00, 299.00, 25, 0),
    ("ELC", "Bluetooth Earbuds Pro Lite", 890.00, 1499.00, 12, 0),
    ("ELC", "65W GaN Wall Charger", 980.00, 1699.00, 10, 0),
    ("ELC", "Mechanical Numeric Keypad", 620.00, 1099.00, 8, 8),
    ("ELC", "LED Desk Study Lamp", 480.00, 899.00, 10, 0),
    ("ELC", "Portable Power Bank 10000mAh", 740.00, 1299.00, 12, 0),
    ("ELC", "Smart Wi-Fi Plug 16A", 410.00, 749.00, 10, 8),
    # HMK - Home & Kitchen (8)
    ("HMK", "Stainless Steel Insulated Flask 1L", 320.00, 599.00, 18, 1),
    ("HMK", "Non-Stick Induction Fry Pan 24cm", 610.00, 1099.00, 10, 1),
    ("HMK", "Airtight Glass Storage Jar Set (3pc)", 380.00, 699.00, 14, 1),
    ("HMK", "Electric Kettle 1.5L Steel", 590.00, 1049.00, 10, 1),
    ("HMK", "Cotton Kitchen Towel Pack (4pc)", 160.00, 299.00, 20, 4),
    ("HMK", "Ceramic Coffee Mug Set (2pc)", 210.00, 399.00, 15, 1),
    ("HMK", "Silicone Cooking Spatula Set", 190.00, 349.00, 16, 1),
    ("HMK", "Bamboo Chopping Board Large", 240.00, 449.00, 12, 1),
    # GRC - Groceries & Staples (8)
    ("GRC", "Aged Basmati Rice 5kg", 440.00, 649.00, 25, 2),
    ("GRC", "Cold-Pressed Mustard Oil 1L", 165.00, 239.00, 30, 2),
    ("GRC", "Organic Toor Dal 1kg", 132.00, 195.00, 25, 2),
    ("GRC", "Whole Wheat Chakki Atta 5kg", 185.00, 269.00, 30, 2),
    ("GRC", "Raw Forest Honey 500g", 220.00, 349.00, 15, 2),
    ("GRC", "Roasted Almonds Value Pack 500g", 390.00, 599.00, 14, 2),
    ("GRC", "Himalayan Pink Salt 1kg", 65.00, 119.00, 20, 2),
    ("GRC", "Masoor Dal Red Lentils 1kg", 98.00, 149.00, 20, 8),
    # PRC - Personal Care (8)
    ("PRC", "Herbal Sulfate-Free Shampoo 300ml", 180.00, 319.00, 20, 3),
    ("PRC", "Aloe Vera Moisturizing Gel 200g", 110.00, 199.00, 20, 3),
    ("PRC", "Vitamin C Foaming Face Wash 150ml", 165.00, 299.00, 18, 3),
    ("PRC", "Natural Sandalwood Soap Pack (4pc)", 120.00, 219.00, 25, 3),
    ("PRC", "SPF 50 Matte Sunscreen Lotion 100ml", 230.00, 399.00, 15, 3),
    ("PRC", "Coconut Hair Care Oil 500ml", 145.00, 249.00, 18, 3),
    ("PRC", "Bamboo Soft Bristle Toothbrush (4pc)", 85.00, 159.00, 20, 3),
    ("PRC", "Charcoal Peel-Off Mask 100g", 130.00, 229.00, 12, 3),
    # APR - Apparel (7)
    ("APR", "Combed Cotton Crew T-Shirt", 240.00, 499.00, 18, 4),
    ("APR", "Classic Linen Casual Shirt", 620.00, 1199.00, 10, 4),
    ("APR", "Stretch Chino Trousers", 710.00, 1399.00, 10, 4),
    ("APR", "Ankle Length Cotton Socks (5pc)", 140.00, 279.00, 24, 4),
    ("APR", "Lightweight Travel Windcheater", 820.00, 1599.00, 8, 4),
    ("APR", "Unisex Canvas Tote Bag", 150.00, 299.00, 15, 4),
    ("APR", "Soft Fleece Home Slippers", 260.00, 499.00, 12, 4),
    # STN - Stationery & Office (7)
    ("STN", "Hardcover Ruled Notebook A5", 95.00, 189.00, 25, 5),
    ("STN", "Gel Pen Smooth Flow Pack (10pc)", 75.00, 149.00, 30, 5),
    ("STN", "Sticky Notes Assorted Cube", 60.00, 119.00, 25, 5),
    ("STN", "Aluminium Laptop Riser Stand", 540.00, 999.00, 10, 5),
    ("STN", "Desk Organizer Mesh Caddy", 210.00, 399.00, 12, 5),
    ("STN", "Whiteboard Marker Set (4pc)", 68.00, 129.00, 20, 5),
    ("STN", "A4 Copier Paper Ream 500 Sheets", 215.00, 329.00, 20, 5),
    # HLW - Health & Wellness (7)
    ("HLW", "Daily Multivitamin Tablets (60ct)", 260.00, 499.00, 18, 6),
    ("HLW", "Omega-3 Fish Oil Capsules (60ct)", 340.00, 649.00, 15, 6),
    ("HLW", "Plant Protein Powder Chocolate 500g", 680.00, 1199.00, 10, 6),
    ("HLW", "Resistance Loop Bands Set (5pc)", 210.00, 399.00, 12, 6),
    ("HLW", "Electrolyte Hydration Sachets (20pc)", 150.00, 279.00, 20, 6),
    ("HLW", "Digital Body Weighing Scale", 520.00, 949.00, 8, 9),
    ("HLW", "Natural Ashwagandha Capsules (60ct)", 190.00, 359.00, 12, 6),
    # BEV - Beverages (7)
    ("BEV", "Assam Orthodox Loose Leaf Tea 500g", 210.00, 369.00, 20, 7),
    ("BEV", "Single-Origin Arabica Filter Coffee 250g", 245.00, 429.00, 18, 7),
    ("BEV", "Darjeeling Green Tea Bags (50ct)", 165.00, 299.00, 20, 7),
    ("BEV", "Cold Brew Coffee Concentrate 250ml", 180.00, 329.00, 15, 7),
    ("BEV", "Mango Pulp Fruit Nectar 1L", 78.00, 139.00, 25, 7),
    ("BEV", "Sparkling Ginger Ale Pack (6x330ml)", 210.00, 349.00, 16, 7),
    ("BEV", "Masala Chai Premix Jar 400g", 195.00, 339.00, 18, 7),
]

# Cohort indices (0..59)
FAST_MOVING_IDX = set([0, 1, 8, 16, 17, 19, 24, 27, 32, 39, 46, 53])       # 12 SKUs
OUT_OF_STOCK_IDX = set([2, 9, 18, 25, 33, 48])                             # 6 SKUs
LOW_STOCK_IDX = set([3, 10, 20, 26, 34, 40, 47, 54, 56, 58])               # 10 SKUs
DEAD_STOCK_IDX = set([4, 7, 15, 31, 36, 44, 51, 59])                       # 8 SKUs
# Remaining 24 SKUs are regular-velocity

COURIERS = ["BlueDart", "Delhivery", "DTDC", "Ecom Express", "Shadowfax", "XpressBees"]
PAYMENT_METHODS = ["UPI", "Bank Transfer", "Credit Card", "Cash", "Debit Card"]
RETURN_REASONS_SALE = [
    "Damaged during transit",
    "Wrong size or variant delivered",
    "Customer changed mind",
    "Defective item reported on arrival",
    "Packaging seal opened",
]
RETURN_REASONS_PURCHASE = [
    "Batch quality below specification",
    "Near-expiry stock received",
    "Outer carton crushed in transit",
    "Short-dated SKU replacement",
]


def _d(val: float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ts(day_date, hour: int, minute: int) -> datetime:
    return datetime.combine(day_date, time(hour, minute), tzinfo=timezone.utc)


def _ensure_demo_identity_and_check_conflicts(db: Session) -> tuple[Organization, User, Membership, Role]:
    """Verify no conflicts exist with reserved identifiers; create/return demo identity."""
    viewer_role = (
        db.query(Role).filter(func.lower(Role.name) == DEMO_ROLE_NAME).first()
    )
    if viewer_role is None:
        raise RuntimeError(f"Required RBAC role '{DEMO_ROLE_NAME}' is missing.")

    org = (
        db.query(Organization)
        .filter(func.lower(Organization.slug) == DEMO_ORG_SLUG)
        .first()
    )
    if org is not None and org.plan != DEMO_ORG_PLAN:
        raise RuntimeError(
            f"Conflict: organization slug '{DEMO_ORG_SLUG}' already exists with "
            f"plan='{org.plan}' (expected plan='{DEMO_ORG_PLAN}'). Aborting without changes."
        )

    existing_users = (
        db.query(User)
        .filter(
            (func.lower(User.email) == DEMO_USER_EMAIL)
            | (func.lower(User.username) == DEMO_USER_USERNAME)
        )
        .all()
    )
    if existing_users:
        if org is None:
            raise RuntimeError(
                f"Conflict: demo user '{DEMO_USER_EMAIL}' / '{DEMO_USER_USERNAME}' already "
                f"exists without a '{DEMO_ORG_SLUG}' demo organization. Aborting without changes."
            )
        for u in existing_users:
            if u.organization_id != org.id:
                raise RuntimeError(
                    f"Conflict: user '{u.username}' ({u.email}) does not belong exclusively "
                    f"to '{DEMO_ORG_SLUG}'. Aborting without changes."
                )
            memberships = db.query(Membership).filter(Membership.user_id == u.id).all()
            for m in memberships:
                if m.organization_id != org.id:
                    raise RuntimeError(
                        f"Conflict: user '{u.username}' holds membership in another organization "
                        f"(org_id={m.organization_id}). Aborting without changes."
                    )
                if m.role_id != viewer_role.id:
                    raise RuntimeError(
                        f"Conflict: user '{u.username}' has non-viewer role_id={m.role_id} in "
                        f"demo organization. Aborting without changes."
                    )
            if u.role_id != viewer_role.id:
                raise RuntimeError(
                    f"Conflict: user '{u.username}' has non-viewer primary role_id={u.role_id}. "
                    f"Aborting without changes."
                )

    if org is None:
        org = Organization(
            name=DEMO_ORG_NAME,
            slug=DEMO_ORG_SLUG,
            plan=DEMO_ORG_PLAN,
            status="active",
        )
        db.add(org)
        db.flush()

    user = existing_users[0] if existing_users else None
    if user is None:
        random_password = secrets.token_urlsafe(32)
        user = User(
            username=DEMO_USER_USERNAME,
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(random_password),
            full_name=DEMO_USER_FULL_NAME,
            role_id=viewer_role.id,
            organization_id=org.id,
            is_active=True,
            email_verified_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()

    membership = (
        db.query(Membership)
        .filter(
            Membership.user_id == user.id,
            Membership.organization_id == org.id,
        )
        .first()
    )
    if membership is None:
        membership = Membership(
            user_id=user.id,
            organization_id=org.id,
            role_id=viewer_role.id,
            status="active",
        )
        db.add(membership)
        db.flush()

    return org, user, membership, viewer_role


def _get_demo_counts(db: Session, org_id: int) -> dict[str, int]:
    return {
        "categories": db.query(func.count(Category.id)).filter(Category.organization_id == org_id).scalar() or 0,
        "suppliers": db.query(func.count(Supplier.id)).filter(Supplier.organization_id == org_id).scalar() or 0,
        "customers": db.query(func.count(Customer.id)).filter(Customer.organization_id == org_id).scalar() or 0,
        "products": db.query(func.count(Product.id)).filter(Product.organization_id == org_id).scalar() or 0,
        "purchases": db.query(func.count(Purchase.id)).filter(Purchase.organization_id == org_id).scalar() or 0,
        "sales_orders": db.query(func.count(SalesOrder.id)).filter(SalesOrder.organization_id == org_id).scalar() or 0,
        "invoices": db.query(func.count(Invoice.id)).filter(Invoice.organization_id == org_id).scalar() or 0,
        "payments": db.query(func.count(Payment.id)).filter(Payment.organization_id == org_id).scalar() or 0,
        "packages": db.query(func.count(Package.id)).filter(Package.organization_id == org_id).scalar() or 0,
        "shipments": db.query(func.count(Shipment.id)).filter(Shipment.organization_id == org_id).scalar() or 0,
        "sales_returns": db.query(func.count(SalesReturn.id)).filter(SalesReturn.organization_id == org_id).scalar() or 0,
        "purchase_returns": db.query(func.count(PurchaseReturn.id)).filter(PurchaseReturn.organization_id == org_id).scalar() or 0,
        "inventory_logs": db.query(func.count(InventoryLog.id)).filter(InventoryLog.organization_id == org_id).scalar() or 0,
        "notifications": db.query(func.count(Notification.id)).filter(Notification.organization_id == org_id).scalar() or 0,
        "system_settings": db.query(func.count(SystemSetting.key)).filter(SystemSetting.organization_id == org_id).scalar() or 0,
    }


def _is_fully_seeded(db: Session, org: Organization, counts: dict[str, int]) -> bool:
    if not (
        counts["categories"] >= MIN_CATEGORIES
        and counts["products"] >= MIN_PRODUCTS
        and counts["suppliers"] >= MIN_SUPPLIERS
        and counts["customers"] >= MIN_CUSTOMERS
        and counts["purchases"] >= MIN_PURCHASES
        and counts["sales_orders"] >= MIN_SALES_ORDERS
        and counts["system_settings"] >= MIN_SETTINGS
        and counts["notifications"] >= MIN_NOTIFICATIONS
    ):
        return False
    # Verify all required setting keys exist
    existing_keys = {
        row[0]
        for row in db.query(SystemSetting.key)
        .filter(SystemSetting.organization_id == org.id)
        .all()
    }
    required_keys = {k for k, _, _ in REQUIRED_SETTINGS}
    return required_keys.issubset(existing_keys)


def _wipe_demo_org_data(db: Session, org_id: int) -> None:
    """Delete ONLY rows belonging to demo org in FK-safe child-to-parent order."""
    ordered_models = [
        Payment,
        InvoiceItem,
        Invoice,
        SalesReturnItem,
        SalesReturn,
        Shipment,
        Package,
        SalesOrderItem,
        SalesOrder,
        PurchaseReturnItem,
        PurchaseReturn,
        PurchaseItem,
        Purchase,
        InventoryLog,
        Notification,
        Product,
        Customer,
        Supplier,
        Category,
        SystemSetting,
        AuditLog,
        RefreshToken,
    ]
    for model in ordered_models:
        db.query(model).filter(model.organization_id == org_id).delete(
            synchronize_session=False
        )
    db.flush()


def _populate_demo_data(db: Session, org: Organization, user: User) -> dict[str, int]:
    """Populate a fresh, internally consistent 180-day NovaMart Retail dataset."""
    rng = random.Random(RNG_SEED)
    now = datetime.now(timezone.utc)
    today = now.date()
    start_date = today - timedelta(days=HISTORY_DAYS)

    # 1. System Settings
    for key, value, desc in REQUIRED_SETTINGS:
        db.add(
            SystemSetting(
                organization_id=org.id,
                key=key,
                value=value,
                description=desc,
            )
        )
    db.flush()

    # 2. Categories
    cat_by_code: dict[str, Category] = {}
    for code, name, desc in CATEGORIES_DATA:
        cat = Category(organization_id=org.id, name=name, description=desc)
        db.add(cat)
        cat_by_code[code] = cat
    db.flush()

    # 3. Suppliers
    suppliers: list[Supplier] = []
    for s in SUPPLIERS_DATA:
        sup = Supplier(
            organization_id=org.id,
            name=s["name"],
            email=s["email"],
            phone=s["phone"],
            gst_number=s["gst_number"],
            address=s["address"],
            is_active=True,
        )
        db.add(sup)
        suppliers.append(sup)
    db.flush()

    # 4. Customers
    customers: list[Customer] = []
    for idx, (full_name, company, city, state, postal) in enumerate(CUSTOMERS_DATA, start=1):
        email_local = full_name.lower().replace(" ", ".")
        cust = Customer(
            organization_id=org.id,
            customer_code=f"CUST-{idx:04d}",
            name=full_name,
            company_name=company,
            email=f"{email_local}@example.com",
            phone=f"981022{idx:04d}",
            billing_address=f"{10 + idx} Commercial Street, {city}",
            shipping_address=f"{10 + idx} Commercial Street, {city}",
            city=city,
            state=state,
            country="India",
            postal_code=postal,
            is_active=True,
        )
        db.add(cust)
        customers.append(cust)
    db.flush()

    # 5. Products (initial quantity=0; reconciled exact final balance written at end)
    cat_seq: dict[str, int] = defaultdict(int)
    products: list[Product] = []
    for idx, (cat_code, name, cost, sell, reorder, sup_idx) in enumerate(PRODUCTS_CATALOG):
        cat_seq[cat_code] += 1
        sku = f"NMR-{cat_code}-{cat_seq[cat_code]:03d}"
        barcode = f"89040000{idx + 1:05d}"
        prod = Product(
            organization_id=org.id,
            name=name,
            description=f"{name} — curated retail SKU for NovaMart Retail.",
            sku=sku,
            barcode=barcode,
            quantity=0,
            cost_price=_d(cost),
            selling_price=_d(sell),
            reorder_level=reorder,
            supplier_id=suppliers[sup_idx].id,
            category_id=cat_by_code[cat_code].id,
        )
        db.add(prod)
        products.append(prod)
    db.flush()

    # -----------------------------------------------------------------------
    # Phase A: Plan 180 days of chronologically ordered domain events in memory
    # -----------------------------------------------------------------------
    # Planned stock-affecting movements per product to compute exact opening stock
    # so stock NEVER goes negative and final quantities hit exact cohort targets.
    po_events: list[dict[str, Any]] = []
    so_events: list[dict[str, Any]] = []

    # 140 RECEIVED POs across the 180 days + 15 ISSUED + 10 DRAFT (= 165 total)
    for po_idx in range(1, 141):
        day_offset = int((po_idx - 1) * (HISTORY_DAYS - 3) / 140)
        order_day = start_date + timedelta(days=day_offset)
        sup_idx = (po_idx - 1) % len(suppliers)
        sup_id = suppliers[sup_idx].id
        # Prefer products from this supplier, otherwise any product
        sup_prod_idxs = [i for i, p in enumerate(products) if p.supplier_id == sup_id]
        pool = sup_prod_idxs if sup_prod_idxs else list(range(len(products)))
        chosen = rng.sample(pool, k=min(len(pool), rng.randint(1, 3)))
        items = []
        for p_idx in chosen:
            if p_idx in DEAD_STOCK_IDX and day_offset > 90:
                qty = rng.randint(4, 10)
            elif p_idx in FAST_MOVING_IDX:
                qty = rng.randint(35, 70)
            elif p_idx in OUT_OF_STOCK_IDX:
                if day_offset > 140:
                    continue
                qty = rng.randint(15, 30)
            elif p_idx in LOW_STOCK_IDX:
                qty = rng.randint(10, 22)
            else:
                qty = rng.randint(15, 40)
            items.append((p_idx, qty))
        if not items:
            p_idx = rng.choice(list(FAST_MOVING_IDX))
            items.append((p_idx, rng.randint(30, 55)))
        po_events.append({
            "seq": po_idx,
            "supplier_id": sup_id,
            "day": order_day,
            "status": "RECEIVED",
            "items": items,
        })

    # 15 ISSUED POs (recent open orders, no stock impact)
    for i in range(15):
        seq = 141 + i
        order_day = today - timedelta(days=rng.randint(1, 14))
        sup_idx = i % len(suppliers)
        sup_id = suppliers[sup_idx].id
        pool = [k for k, p in enumerate(products) if p.supplier_id == sup_id] or list(range(len(products)))
        chosen = rng.sample(pool, k=min(len(pool), rng.randint(1, 2)))
        items = [(p_idx, rng.randint(15, 40)) for p_idx in chosen]
        po_events.append({
            "seq": seq,
            "supplier_id": sup_id,
            "day": order_day,
            "status": "ISSUED",
            "items": items,
        })

    # 10 DRAFT POs (no stock impact)
    for i in range(10):
        seq = 156 + i
        order_day = today - timedelta(days=rng.randint(0, 7))
        sup_idx = (i + 3) % len(suppliers)
        sup_id = suppliers[sup_idx].id
        pool = [k for k, p in enumerate(products) if p.supplier_id == sup_id] or list(range(len(products)))
        chosen = rng.sample(pool, k=min(len(pool), rng.randint(1, 2)))
        items = [(p_idx, rng.randint(10, 30)) for p_idx in chosen]
        po_events.append({
            "seq": seq,
            "supplier_id": sup_id,
            "day": order_day,
            "status": "DRAFT",
            "items": items,
        })

    # Build SHIPPED Sales Orders:
    # We generate 3 orders per day across the 180 days (540 SHIPPED SOs!) so every
    # fast-moving SKU has continuous DAILY demand over the full 180-day window with
    # clear weekly seasonality (Fri-Sun boost), mild upward trend, and promo spikes.
    fast_list = sorted(FAST_MOVING_IDX)
    regular_list = [i for i in range(len(products)) if i not in FAST_MOVING_IDX and i not in DEAD_STOCK_IDX and i not in OUT_OF_STOCK_IDX and i not in LOW_STOCK_IDX]
    low_list = sorted(LOW_STOCK_IDX)
    oos_list = sorted(OUT_OF_STOCK_IDX)
    dead_list = sorted(DEAD_STOCK_IDX)

    for day_offset in range(HISTORY_DAYS):
        sale_day = start_date + timedelta(days=day_offset)
        dow = sale_day.weekday()  # 0=Mon .. 6=Sun
        # Weekly seasonality: stronger Fri-Sun
        weekend_mult = 1.45 if dow >= 4 else (0.92 if dow in (0, 1) else 1.08)
        # Mild upward trend over 180 days (1.0 -> 1.32)
        trend_mult = 1.0 + 0.32 * (day_offset / max(1, HISTORY_DAYS - 1))
        # Periodic promo spikes (every 28 days for 3 days)
        promo_mult = 1.6 if (day_offset % 28 in (10, 11, 12)) else 1.0

        # Partition the 12 fast-moving SKUs across 3 daily orders (4 fast SKUs per order)
        # so EVERY fast-moving SKU is sold EVERY SINGLE DAY in the last 180 days!
        for slot in range(3):
            slot_fast = fast_list[slot * 4 : (slot + 1) * 4]
            item_map: dict[int, int] = {}
            for p_idx in slot_fast:
                base = 3.0 + (p_idx % 4) * 1.2
                qty = max(1, int(round(base * weekend_mult * trend_mult * promo_mult + rng.gauss(0, 0.8))))
                item_map[p_idx] = qty

            # Add 1-2 regular velocity SKUs
            for p_idx in rng.sample(regular_list, k=rng.randint(1, 2)):
                item_map[p_idx] = rng.randint(1, 4)

            # Occasionally include low-stock SKUs
            if rng.random() < 0.28:
                p_idx = rng.choice(low_list)
                item_map[p_idx] = item_map.get(p_idx, 0) + rng.randint(1, 3)

            # Out-of-stock SKUs sell steadily up to day_offset 174 (then remain at 0)
            if day_offset <= 174 and rng.random() < 0.25:
                p_idx = rng.choice(oos_list)
                item_map[p_idx] = item_map.get(p_idx, 0) + rng.randint(2, 5)

            # Dead-stock SKUs ONLY sell during the first 105 days (no sales in last 75 days!)
            if day_offset < 105 and rng.random() < 0.14:
                p_idx = rng.choice(dead_list)
                item_map[p_idx] = item_map.get(p_idx, 0) + rng.randint(1, 2)

            so_events.append({
                "day": sale_day,
                "slot": slot,
                "status": "SHIPPED",
                "customer_id": rng.choice(customers).id,
                "payment_method": rng.choice(PAYMENT_METHODS),
                "items": list(item_map.items()),
            })

    # Add 20 PACKED and 20 DRAFT SOs (unfulfilled, no stock deduction)
    for i in range(20):
        so_events.append({
            "day": today - timedelta(days=rng.randint(0, 5)),
            "slot": 3,
            "status": "PACKED",
            "customer_id": rng.choice(customers).id,
            "payment_method": rng.choice(PAYMENT_METHODS),
            "items": [(p_idx, rng.randint(1, 3)) for p_idx in rng.sample(regular_list + fast_list, k=2)],
        })
    for i in range(20):
        so_events.append({
            "day": today - timedelta(days=rng.randint(0, 3)),
            "slot": 4,
            "status": "DRAFT",
            "customer_id": rng.choice(customers).id,
            "payment_method": rng.choice(PAYMENT_METHODS),
            "items": [(p_idx, rng.randint(1, 3)) for p_idx in rng.sample(regular_list + fast_list, k=2)],
        })

    # -----------------------------------------------------------------------
    # Phase B: Compute exact opening stock per product (no negative balance)
    # -----------------------------------------------------------------------
    timeline: dict[int, list[tuple[Any, int, int]]] = defaultdict(list)
    for pe in po_events:
        if pe["status"] == "RECEIVED":
            for p_idx, qty in pe["items"]:
                timeline[p_idx].append((pe["day"], 0, qty))
    for se in so_events:
        if se["status"] == "SHIPPED":
            for p_idx, qty in se["items"]:
                timeline[p_idx].append((se["day"], 1, -qty))

    opening_stock: dict[int, int] = {}
    for p_idx, prod in enumerate(products):
        events = sorted(timeline[p_idx], key=lambda x: (x[0], x[1]))
        running = 0
        min_running = 0
        for _, _, delta in events:
            running += delta
            if running < min_running:
                min_running = running
        # Minimum opening stock so balance never dips below 0
        min_open = max(0, -min_running)
        final_with_min = running + min_open

        if p_idx in OUT_OF_STOCK_IDX:
            # Make final balance EXACTLY 0 by selling any surplus on its last shipped order
            # (or setting opening stock == min_open and adding final balance to a late sale)
            opening_stock[p_idx] = min_open
            if final_with_min > 0:
                # Add surplus depletion to the last SHIPPED order (on day_offset <= 174)
                oos_sale_day = today - timedelta(days=rng.randint(4, 9))
                so_events.append({
                    "day": oos_sale_day,
                    "slot": 5,
                    "status": "SHIPPED",
                    "customer_id": rng.choice(customers).id,
                    "payment_method": rng.choice(PAYMENT_METHODS),
                    "items": [(p_idx, final_with_min)],
                })
        elif p_idx in LOW_STOCK_IDX:
            target_final = rng.randint(1, prod.reorder_level)
            if final_with_min <= target_final:
                opening_stock[p_idx] = min_open + (target_final - final_with_min)
            else:
                # Sell down surplus so final balance lands cleanly inside 1..reorder_level
                opening_stock[p_idx] = min_open
                surplus = final_with_min - target_final
                so_events.append({
                    "day": today - timedelta(days=rng.randint(2, 6)),
                    "slot": 5,
                    "status": "SHIPPED",
                    "customer_id": rng.choice(customers).id,
                    "payment_method": rng.choice(PAYMENT_METHODS),
                    "items": [(p_idx, surplus)],
                })
        else:
            # Healthy stock above reorder_level
            desired_min_final = prod.reorder_level + rng.randint(18, 95)
            extra = max(0, desired_min_final - final_with_min)
            opening_stock[p_idx] = min_open + extra

    # -----------------------------------------------------------------------
    # Phase C: Persist entities & collect InventoryLog events for strict
    #          chronological replay (timestamp order == id order)
    # -----------------------------------------------------------------------
    ledger: dict[int, int] = {}
    pending_logs: list[tuple[datetime, int, int, dict[str, Any]]] = []
    log_seq = 0
    opening_ts = _ts(start_date - timedelta(days=1), 8, 0)
    for p_idx, prod in enumerate(products):
        qty0 = opening_stock[p_idx]
        ledger[prod.id] = qty0
        if qty0 > 0:
            log_seq += 1
            pending_logs.append((
                opening_ts,
                0,
                log_seq,
                {
                    "product_id": prod.id,
                    "change_type": "OPENING_STOCK",
                    "reference_type": "INITIAL_LOAD",
                    "reference_id": prod.id,
                    "quantity_changed": qty0,
                    "timestamp": opening_ts,
                },
            ))
    db.flush()

    # Build a unified chronological event list so InventoryLog timestamps &
    # previous_quantity -> new_quantity transitions are strictly monotonic.
    # Event kinds: ("PO", po_event), ("SO", so_event)
    combined_events: list[tuple[datetime, int, str, dict[str, Any]]] = []
    for pe in po_events:
        dt = _ts(pe["day"], 9, rng.randint(0, 50))
        combined_events.append((dt, 0, "PO", pe))
    for se in so_events:
        hour = 11 + min(se["slot"], 5) * 2
        dt = _ts(se["day"], min(hour, 22), rng.randint(0, 59))
        combined_events.append((dt, 1, "SO", se))
    combined_events.sort(key=lambda x: (x[0], x[1]))

    received_pos: list[tuple[Purchase, list[PurchaseItem], datetime]] = []
    shipped_sos: list[tuple[SalesOrder, list[SalesOrderItem], datetime]] = []
    pkg_counter = 0

    for event_dt, _, kind, payload in combined_events:
        if kind == "PO":
            total_amt = Decimal("0.00")
            po = Purchase(
                organization_id=org.id,
                supplier_id=payload["supplier_id"],
                user_id=user.id,
                purchase_date=event_dt,
                order_date=event_dt,
                expected_delivery_date=event_dt + timedelta(days=rng.randint(3, 10)),
                po_number=f"PO-NMR-{payload['seq']:04d}",
                tax_rate=TAX_RATE_PCT,
                discount_rate=Decimal("0.00"),
                shipping_charges=_d(rng.choice([0, 250, 450, 600])),
                payment_terms="Net 30",
                delivery_address="NovaMart Central Warehouse, Mumbai 400093",
                status=payload["status"],
                total_amount=Decimal("0.00"),
                notes="Synthetic demo purchase order",
                created_at=event_dt,
            )
            db.add(po)
            db.flush()

            po_items: list[PurchaseItem] = []
            for p_idx, qty in payload["items"]:
                prod = products[p_idx]
                unit_price = _d(prod.cost_price)
                subtotal = _d(unit_price * qty)
                received_q = qty if payload["status"] == "RECEIVED" else 0
                remaining_q = 0 if payload["status"] == "RECEIVED" else qty
                pi = PurchaseItem(
                    organization_id=org.id,
                    purchase_id=po.id,
                    product_id=prod.id,
                    ordered_quantity=qty,
                    received_quantity=received_q,
                    remaining_quantity=remaining_q,
                    unit_price=unit_price,
                    subtotal=subtotal,
                )
                db.add(pi)
                po_items.append(pi)
                total_amt += subtotal

                if payload["status"] == "RECEIVED":
                    prev_q = ledger[prod.id]
                    new_q = prev_q + qty
                    ledger[prod.id] = new_q
                    log_seq += 1
                    pending_logs.append((
                        event_dt,
                        1,
                        log_seq,
                        {
                            "product_id": prod.id,
                            "change_type": "PURCHASE_RECEIPT",
                            "reference_type": "PURCHASE",
                            "reference_id": po.id,
                            "quantity_changed": qty,
                            "timestamp": event_dt,
                        },
                    ))

            po.total_amount = _d(total_amt + (po.shipping_charges or Decimal("0.00")))
            if payload["status"] == "RECEIVED":
                received_pos.append((po, po_items, event_dt))

        else:  # SO
            total_amt = Decimal("0.00")
            so = SalesOrder(
                organization_id=org.id,
                user_id=user.id,
                customer_id=payload["customer_id"],
                status=payload["status"],
                payment_method=payload["payment_method"],
                sale_date=event_dt,
                total_amount=Decimal("0.00"),
                created_at=event_dt,
            )
            db.add(so)
            db.flush()

            so_items: list[SalesOrderItem] = []
            for p_idx, qty in payload["items"]:
                prod = products[p_idx]
                unit_price = _d(prod.selling_price)
                cost_at_sale = _d(prod.cost_price)
                subtotal = _d(unit_price * qty)
                soi = SalesOrderItem(
                    organization_id=org.id,
                    sales_order_id=so.id,
                    product_id=prod.id,
                    quantity=qty,
                    unit_price=unit_price,
                    cost_price_at_sale=cost_at_sale,
                    subtotal=subtotal,
                )
                db.add(soi)
                so_items.append(soi)
                total_amt += subtotal

                if payload["status"] == "SHIPPED":
                    prev_q = ledger[prod.id]
                    new_q = prev_q - qty
                    if new_q < 0:
                        raise RuntimeError(
                            f"Invariant violation: negative stock simulated for {prod.sku} "
                            f"({prev_q} - {qty} = {new_q})"
                        )
                    ledger[prod.id] = new_q
                    log_seq += 1
                    pending_logs.append((
                        event_dt,
                        2,
                        log_seq,
                        {
                            "product_id": prod.id,
                            "change_type": "SALE",
                            "reference_type": "SALES_ORDER",
                            "reference_id": so.id,
                            "quantity_changed": -qty,
                            "timestamp": event_dt,
                        },
                    ))

            so.total_amount = _d(total_amt)

            if payload["status"] in ("PACKED", "SHIPPED"):
                pkg_counter += 1
                pkg = Package(
                    organization_id=org.id,
                    sales_order_id=so.id,
                    package_number=f"PKG-NMR-{pkg_counter:05d}",
                    status="SHIPPED" if payload["status"] == "SHIPPED" else "PACKED",
                    created_at=event_dt,
                )
                db.add(pkg)
                db.flush()

                if payload["status"] == "SHIPPED":
                    courier = rng.choice(COURIERS)
                    db.add(
                        Shipment(
                            organization_id=org.id,
                            package_id=pkg.id,
                            tracking_number=f"TRK{courier[:2].upper()}{pkg_counter:07d}",
                            courier=courier,
                            shipped_date=event_dt + timedelta(hours=2),
                        )
                    )
                    shipped_sos.append((so, so_items, event_dt))

    db.flush()

    # 6. Sales Returns (~15) — strictly for products that stay non-negative
    #    (RETURN_IN increases stock; pick from early/healthy SOs to avoid affecting OOS/LOW targets)
    healthy_prod_ids = {
        products[i].id
        for i in range(len(products))
        if i not in OUT_OF_STOCK_IDX and i not in LOW_STOCK_IDX
    }
    eligible_sos_for_return = [
        (so, items, dt)
        for so, items, dt in shipped_sos[:-30]
        if any(it.product_id in healthy_prod_ids for it in items)
    ]
    sr_count = 0
    for so, items, so_dt in rng.sample(eligible_sos_for_return, k=min(15, len(eligible_sos_for_return))):
        cand = [it for it in items if it.product_id in healthy_prod_ids and it.quantity >= 1]
        if not cand:
            continue
        it = cand[0]
        ret_qty = 1
        ret_dt = min(now - timedelta(hours=1), so_dt + timedelta(days=rng.randint(2, 7)))
        refund = _d(it.unit_price * ret_qty)
        sr = SalesReturn(
            organization_id=org.id,
            sales_order_id=so.id,
            return_date=ret_dt,
            status="PROCESSED",
            notes="Synthetic demo customer return",
            created_by=user.id,
            total_refund_amount=refund,
        )
        db.add(sr)
        db.flush()
        db.add(
            SalesReturnItem(
                organization_id=org.id,
                sales_return_id=sr.id,
                product_id=it.product_id,
                quantity=ret_qty,
                refund_amount=refund,
                reason=rng.choice(RETURN_REASONS_SALE),
            )
        )
        prev_q = ledger[it.product_id]
        new_q = prev_q + ret_qty
        ledger[it.product_id] = new_q
        log_seq += 1
        pending_logs.append((
            ret_dt,
            3,
            log_seq,
            {
                "product_id": it.product_id,
                "change_type": "RETURN_IN",
                "reference_type": "SALES_RETURN",
                "reference_id": sr.id,
                "quantity_changed": ret_qty,
                "timestamp": ret_dt,
            },
        ))
        sr_count += 1

    # 7. Purchase Returns (~10) — only for healthy products with plenty of surplus
    eligible_pos_for_return = [
        (po, items, dt)
        for po, items, dt in received_pos[:-10]
        if any(it.product_id in healthy_prod_ids and ledger[it.product_id] > 10 for it in items)
    ]
    pr_count = 0
    for po, items, po_dt in rng.sample(eligible_pos_for_return, k=min(10, len(eligible_pos_for_return))):
        cand = [it for it in items if it.product_id in healthy_prod_ids and ledger[it.product_id] > 10]
        if not cand:
            continue
        it = cand[0]
        ret_qty = 1
        ret_dt = min(now - timedelta(hours=1), po_dt + timedelta(days=rng.randint(3, 8)))
        refund = _d(it.unit_price * ret_qty)
        pr = PurchaseReturn(
            organization_id=org.id,
            purchase_id=po.id,
            return_date=ret_dt,
            status="COMPLETED",
            total_refund_amount=refund,
            notes="Synthetic demo supplier return",
            created_by=user.id,
        )
        db.add(pr)
        db.flush()
        db.add(
            PurchaseReturnItem(
                organization_id=org.id,
                purchase_return_id=pr.id,
                product_id=it.product_id,
                quantity=ret_qty,
                refund_amount=refund,
                reason=rng.choice(RETURN_REASONS_PURCHASE),
            )
        )
        prev_q = ledger[it.product_id]
        new_q = prev_q - ret_qty
        ledger[it.product_id] = new_q
        log_seq += 1
        pending_logs.append((
            ret_dt,
            4,
            log_seq,
            {
                "product_id": it.product_id,
                "change_type": "RETURN_OUT",
                "reference_type": "PURCHASE_RETURN",
                "reference_id": pr.id,
                "quantity_changed": -ret_qty,
                "timestamp": ret_dt,
            },
        ))
        pr_count += 1

    # Replay all stock movements in strict chronological order so BOTH timestamp
    # ordering and primary-key ID ordering yield identical continuous balances.
    pending_logs.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    replayed_balance: dict[int, int] = defaultdict(int)
    for _, _, _, entry in pending_logs:
        pid = entry["product_id"]
        prev_q = replayed_balance[pid]
        new_q = prev_q + entry["quantity_changed"]
        if new_q < 0:
            raise RuntimeError(
                f"Chronological replay invariant violation for product_id={pid}: "
                f"{prev_q} + ({entry['quantity_changed']}) = {new_q}"
            )
        replayed_balance[pid] = new_q
        db.add(
            InventoryLog(
                organization_id=org.id,
                product_id=pid,
                performed_by=user.id,
                change_type=entry["change_type"],
                reference_type=entry["reference_type"],
                reference_id=entry["reference_id"],
                quantity_changed=entry["quantity_changed"],
                previous_quantity=prev_q,
                new_quantity=new_q,
                timestamp=entry["timestamp"],
            )
        )

    # Sync final reconciled stock quantities onto Product rows
    for prod in products:
        final_qty = replayed_balance[prod.id]
        if final_qty < 0:
            raise RuntimeError(f"Final stock negative for {prod.sku}: {final_qty}")
        prod.quantity = final_qty
    db.flush()

    # 8. Invoices & Payments for 420 shipped SOs across PAID, PARTIALLY_PAID, SENT, DRAFT, VOID
    status_weights = (
        ["PAID"] * 300
        + ["PARTIALLY_PAID"] * 45
        + ["SENT"] * 40
        + ["DRAFT"] * 20
        + ["VOID"] * 15
    )
    inv_sos = shipped_sos[-420:] if len(shipped_sos) >= 420 else shipped_sos
    for inv_idx, (so, so_items, so_dt) in enumerate(inv_sos, start=1):
        status = status_weights[(inv_idx - 1) % len(status_weights)]
        subtotal = sum((_d(it.subtotal) for it in so_items), Decimal("0.00"))
        discount = _d(subtotal * Decimal("0.05")) if inv_idx % 5 == 0 else Decimal("0.00")
        taxable = subtotal - discount
        tax = _d(taxable * TAX_RATE_PCT / Decimal("100"))
        shipping = _d(Decimal("99.00") if taxable < Decimal("1500.00") else Decimal("0.00"))
        total = _d(taxable + tax + shipping)

        if status == "PAID":
            paid = total
            balance = Decimal("0.00")
        elif status == "PARTIALLY_PAID":
            paid = _d(total * Decimal("0.50"))
            balance = _d(total - paid)
        elif status == "VOID":
            paid = Decimal("0.00")
            balance = Decimal("0.00")
        else:  # SENT, DRAFT
            paid = Decimal("0.00")
            balance = total

        inv = Invoice(
            organization_id=org.id,
            invoice_number=f"INV-NMR-{inv_idx:05d}",
            sales_order_id=so.id,
            customer_id=so.customer_id,
            issue_date=so_dt,
            due_date=so_dt + timedelta(days=30),
            subtotal=subtotal,
            tax_amount=tax,
            discount_amount=discount,
            shipping_charge=shipping,
            total_amount=total,
            amount_paid=paid,
            balance_due=balance,
            notes="Thank you for shopping with NovaMart Retail.",
            terms_and_conditions="Payment due within 30 days of invoice date.",
            status=status,
            created_by=user.id,
            created_at=so_dt,
        )
        db.add(inv)
        db.flush()

        for it in so_items:
            line_sub = _d(it.subtotal)
            line_tax = _d(line_sub * TAX_RATE_PCT / Decimal("100"))
            db.add(
                InvoiceItem(
                    organization_id=org.id,
                    invoice_id=inv.id,
                    product_id=it.product_id,
                    quantity=it.quantity,
                    unit_price=_d(it.unit_price),
                    discount=Decimal("0.00"),
                    tax=line_tax,
                    subtotal=line_sub,
                )
            )

        if paid > Decimal("0.00"):
            db.add(
                Payment(
                    organization_id=org.id,
                    invoice_id=inv.id,
                    payment_reference=f"PAY-NMR-{inv_idx:05d}",
                    payment_method=so.payment_method or rng.choice(PAYMENT_METHODS),
                    payment_date=min(now, so_dt + timedelta(days=rng.randint(0, 5))),
                    amount=paid,
                    notes="Demo invoice payment recorded.",
                )
            )

    # 9. Sample Notifications for demo_user inside demo_org
    for p_idx in sorted(OUT_OF_STOCK_IDX):
        prod = products[p_idx]
        db.add(
            Notification(
                organization_id=org.id,
                user_id=user.id,
                type="OUT_OF_STOCK",
                title=f"Out of Stock: {prod.name}",
                message=f"SKU {prod.sku} has reached 0 units on hand. Reorder recommended.",
                is_read=False,
                reference_id=prod.id,
                created_at=now - timedelta(hours=rng.randint(2, 36)),
            )
        )
    for p_idx in sorted(LOW_STOCK_IDX)[:6]:
        prod = products[p_idx]
        db.add(
            Notification(
                organization_id=org.id,
                user_id=user.id,
                type="LOW_STOCK",
                title=f"Low Stock Alert: {prod.name}",
                message=(
                    f"SKU {prod.sku} is down to {prod.quantity} units "
                    f"(reorder level: {prod.reorder_level})."
                ),
                is_read=False,
                reference_id=prod.id,
                created_at=now - timedelta(hours=rng.randint(4, 48)),
            )
        )
    for po, _, po_dt in received_pos[-4:]:
        db.add(
            Notification(
                organization_id=org.id,
                user_id=user.id,
                type="PURCHASE_RECEIVED",
                title=f"Purchase Order Received: {po.po_number}",
                message=f"PO {po.po_number} (₹{po.total_amount}) has been received into stock.",
                is_read=True,
                reference_id=po.id,
                created_at=po_dt,
            )
        )
    for so, _, so_dt in shipped_sos[-4:]:
        db.add(
            Notification(
                organization_id=org.id,
                user_id=user.id,
                type="SALES_SHIPPED",
                title=f"Order Shipped: SO #{so.id}",
                message=f"Sales order #{so.id} (₹{so.total_amount}) has been dispatched.",
                is_read=True,
                reference_id=so.id,
                created_at=so_dt,
            )
        )

    db.flush()
    return _get_demo_counts(db, org.id)


def seed_demo(db: Optional[Session] = None, refresh: bool = False) -> dict[str, Any]:
    """Run the idempotent NovaMart Retail demo seeder.

    Returns a summary dictionary with keys:
        status: "already_seeded" | "seeded" | "refreshed"
        organization_id: int
        organization_slug: str
        demo_user_id: int
        demo_user_email: str
        counts: dict[str, int]
    """
    owns_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        # Ensure standard RBAC roles exist (may commit only if missing roles are added)
        seed_roles(session)

        # Conflict check + demo org/user/membership bootstrap inside transaction
        org, user, _membership, _role = _ensure_demo_identity_and_check_conflicts(session)
        existing_counts = _get_demo_counts(session, org.id)

        if not refresh and _is_fully_seeded(session, org, existing_counts):
            # Cleanly persist org/user if any missing metadata was synced
            session.commit()
            print(f"[seed_demo] '{DEMO_ORG_NAME}' ({DEMO_ORG_SLUG}) is already fully seeded. No changes made.")
            return {
                "status": "already_seeded",
                "organization_id": org.id,
                "organization_slug": org.slug,
                "demo_user_id": user.id,
                "demo_user_email": user.email,
                "counts": existing_counts,
            }

        action = "refreshed" if refresh else "seeded"
        if refresh or any(v > 0 for v in existing_counts.values()):
            _wipe_demo_org_data(session, org.id)

        counts = _populate_demo_data(session, org, user)
        session.commit()
        print(f"[seed_demo] Successfully {action} '{DEMO_ORG_NAME}' ({DEMO_ORG_SLUG}).")
        for key, val in counts.items():
            print(f"   {key}: {val}")
        return {
            "status": action,
            "organization_id": org.id,
            "organization_slug": org.slug,
            "demo_user_id": user.id,
            "demo_user_email": user.email,
            "counts": counts,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Idempotent synthetic demo data seeder for NovaMart Retail."
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Atomically wipe ONLY demo org rows and re-seed fresh 180-day data.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        seed_demo(refresh=args.refresh)
    except Exception as exc:
        print(f"[seed_demo] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
