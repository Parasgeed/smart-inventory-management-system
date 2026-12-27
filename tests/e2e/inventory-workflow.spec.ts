import { test, expect } from '@playwright/test';
import { FRONTEND_URL, loginViaUI } from './helpers';

test.describe('Inventory Management E2E Workflow', () => {
  test.beforeEach(async ({ page }) => {
    await loginViaUI(page);
  });

  test('End-to-End Inventory Workflow', async ({ page }, testInfo) => {
    const uniqueId = `${Date.now()}${testInfo.workerIndex}`;
    const supplierName = `E2E Supplier ${uniqueId}`;
    const categoryName = `E2E Category ${uniqueId}`;
    const productName = `E2E Product ${uniqueId}`;
    const sku = `SKU-${uniqueId}`;

    // 1. Create Supplier (using real form field names & RFC 2606 @example.com)
    await page.goto(`${FRONTEND_URL}/suppliers`);
    await page.getByRole('button', { name: 'Add Supplier' }).click();
    await page.locator('form input[name="name"]').fill(supplierName);
    await page.locator('form input[name="phone"]').fill(`9${uniqueId}`.slice(0, 10));
    await page.locator('form input[name="email"]').fill(`supplier${uniqueId}@example.com`);
    await page.locator('form textarea[name="address"]').fill('123 Test St');
    await page.getByRole('button', { name: 'Create Supplier' }).click();
    await expect(page.getByText(supplierName)).toBeVisible();

    // 2. Add Category & Product (Via Products Page)
    await page.goto(`${FRONTEND_URL}/products`);
    await page.getByRole('button', { name: 'Add Product' }).click();
    await page.getByRole('button', { name: '+ New Category' }).first().click();
    await page.getByPlaceholder('e.g. Electronics, Hardware').fill(categoryName);
    await page.getByRole('button', { name: 'Save & Select' }).click();
    await expect(page.getByPlaceholder('e.g. Electronics, Hardware')).toBeHidden();

    // 3. Create Product
    await page.locator('form input[name="name"]').fill(productName);
    await page.locator('form input[name="sku"]').fill(sku);
    await page.locator('form select[name="category_id"]').selectOption({ label: categoryName });
    await page.locator('form select[name="supplier_id"]').selectOption({ label: supplierName });
    await page.locator('form input[name="cost_price"]').fill('100');
    await page.locator('form input[name="selling_price"]').fill('150');
    await page.locator('form input[name="quantity"]').fill('10');
    await page.locator('form input[name="reorder_level"]').fill('5');
    await page.getByRole('button', { name: 'Create Product' }).click();

    // Search and verify product
    await page.getByPlaceholder('Search by name, SKU or barcode...').fill(sku);
    await expect(page.getByText(productName)).toBeVisible();

    // 4. Create Purchase Order
    await page.goto(`${FRONTEND_URL}/purchases`);
    await page.getByRole('button', { name: 'New Purchase' }).click();
    await page.getByPlaceholder('e.g. PO-2026-0012').fill(`PO-${uniqueId}`);
    await page.locator('form select:has(option:has-text("Select Supplier"))').selectOption({ label: supplierName });
    await page.locator('form select:has(option:has-text("Select Product"))').first().selectOption({ label: `${productName} (SKU: ${sku})` });
    await page.locator('form input[type="number"]').first().fill('50');
    await page.locator('form input[type="number"]').nth(1).fill('100');
    await page.getByRole('button', { name: 'Record PO' }).click();
    await expect(page.getByRole('heading', { name: 'Record Purchase Order' })).toBeHidden();

    // Issue and Receive PO
    await page.getByRole('row', { name: supplierName }).first().click();
    await page.getByRole('button', { name: 'Issue PO' }).click();
    await page.getByRole('button', { name: 'Yes, Confirm' }).click();
    await expect(page.getByRole('cell', { name: 'ISSUED' }).first()).toBeVisible();
    await page.getByRole('button', { name: 'Receive Stock' }).click();
    await expect(page.getByRole('cell', { name: 'RECEIVED' }).first()).toBeVisible();

    // Verify Inventory Increased (10 + 50 = 60)
    await page.goto(`${FRONTEND_URL}/products`);
    await page.getByPlaceholder('Search by name, SKU or barcode...').fill(sku);
    await expect(page.getByText('60', { exact: true })).toBeVisible();

    // 5. Create Sales Order
    await page.goto(`${FRONTEND_URL}/sales`);
    await page.getByRole('button', { name: 'New Order' }).click();
    await page.locator('select:has(option:has-text("Select Product"))').first().selectOption({ label: `${productName} (SKU: ${sku}, Qty: 60)` });
    await page.getByRole('spinbutton').first().fill('10');
    await page.getByRole('button', { name: 'Create Draft Order' }).click();

    // Complete/Ship Sales Order
    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Pack Order' }).click();
    await page.getByPlaceholder('PKG-001').fill(`PKG-${uniqueId}`);
    await page.getByRole('button', { name: 'Confirm Packing' }).click();
    await expect(page.getByRole('heading', { name: 'Pack Order' })).toBeHidden();

    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Ship Order (Deduct Stock)' }).click();
    await page.getByPlaceholder('FedEx, Delhivery...').fill('FedEx');
    await page.getByPlaceholder('TRK-987654321').fill(`TRK-${uniqueId}`);
    await page.getByRole('button', { name: 'Dispatch & Deduct Stock' }).click();
    await expect(page.getByRole('heading', { name: 'Ship Order' })).toBeHidden();

    // Verify Inventory Decreased (60 - 10 = 50)
    await page.goto(`${FRONTEND_URL}/products`);
    await page.getByPlaceholder('Search by name, SKU or barcode...').fill(sku);
    await expect(page.getByText('50', { exact: true })).toBeVisible();

    // 6. Check Reports
    await page.goto(`${FRONTEND_URL}/reports`);
    await page.getByRole('button', { name: 'Inventory Reports' }).click();
    const reportRow = page.getByRole('row', { name: productName });
    await expect(reportRow.getByRole('cell', { name: productName })).toBeVisible();
    await expect(reportRow.getByRole('cell', { name: '50', exact: true })).toBeVisible();

    // 7. Check Dashboard
    await page.goto(`${FRONTEND_URL}/`);
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  });
});
