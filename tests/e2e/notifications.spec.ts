import { test, expect } from '@playwright/test';
import { API_URL, FRONTEND_URL, loginViaAPI, loginViaUI } from './helpers';

test.describe('Notifications Feature E2E', () => {
  let sku = '';
  let productId = '';
  let supplierId = '';
  let categoryId = '';
  let uniqueId = '';
  let token = '';

  test.beforeEach(async ({ request, page }, testInfo) => {
    uniqueId = `${Date.now()}${testInfo.workerIndex}`;
    token = await loginViaAPI(request);

    // Create Supplier via API (RFC 2606 @example.com)
    const supRes = await request.post(`${API_URL}/suppliers/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        name: `Notif Sup ${uniqueId}`,
        phone: `9876${uniqueId}`.slice(-10),
        email: `nsup${uniqueId}@example.com`,
      },
    });
    expect(supRes.ok()).toBeTruthy();
    supplierId = (await supRes.json()).id.toString();

    // Create Category via API
    const catRes = await request.post(`${API_URL}/categories/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { name: `Notif Cat ${uniqueId}`, description: 'Test' },
    });
    expect(catRes.ok()).toBeTruthy();
    categoryId = (await catRes.json()).id.toString();

    // Create Product via API with Quantity 10, Reorder Level 5
    sku = `NSKU-${uniqueId}`;
    const prodRes = await request.post(`${API_URL}/products/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        name: `Notif Prod ${uniqueId}`,
        sku,
        barcode: `BAR-${uniqueId}`,
        description: 'Test product for notification',
        cost_price: 10,
        selling_price: 20,
        reorder_level: 5,
        quantity: 10,
        category_id: parseInt(categoryId, 10),
        supplier_id: parseInt(supplierId, 10),
      },
    });
    expect(prodRes.ok()).toBeTruthy();
    productId = (await prodRes.json()).id.toString();

    await loginViaUI(page);
  });

  test.afterEach(async ({ request }) => {
    if (token && (productId || supplierId || categoryId)) {
      await request.post(`${API_URL}/test-cleanup/teardown`, {
        headers: { Authorization: `Bearer ${token}` },
        data: {
          product_id: productId ? parseInt(productId, 10) : undefined,
          supplier_id: supplierId ? parseInt(supplierId, 10) : undefined,
          category_id: categoryId ? parseInt(categoryId, 10) : undefined,
          unique_id: uniqueId,
        },
      });
    }
  });

  test('should trigger and display a low stock notification when stock drops below reorder level', async ({ page }) => {
    // 1. Create Sales Order to reduce stock by 6 (New Stock = 4 <= Reorder Level 5)
    await page.goto(`${FRONTEND_URL}/sales`);
    await page.getByRole('button', { name: 'New Order' }).click();
    await page.locator('select:has(option:has-text("Select Product"))').first().selectOption({ value: productId });
    await page.getByRole('spinbutton').first().fill('6');
    await page.getByRole('button', { name: 'Create Draft Order' }).click();

    // 2. Pack and Ship Sales Order (deducts stock)
    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Pack Order' }).click();
    await page.getByPlaceholder('PKG-001').fill(`PKG-${uniqueId}`);
    await page.getByRole('button', { name: 'Confirm Packing' }).click();
    await expect(page.getByRole('heading', { name: 'Pack Order' })).toBeHidden();

    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Ship Order (Deduct Stock)' }).click();
    await page.getByPlaceholder('FedEx, Delhivery...').fill('TestCarrier');
    await page.getByPlaceholder('TRK-987654321').fill(`TRK-${uniqueId}`);
    await page.getByRole('button', { name: 'Dispatch & Deduct Stock' }).click();
    await expect(page.getByRole('heading', { name: 'Ship Order' })).toBeHidden();

    // 3. Reload to fetch fresh notifications immediately
    await page.reload();
    const unreadBadge = page.locator('.bg-red-500');
    await expect(unreadBadge.first()).toBeVisible();
    await unreadBadge.first().locator('..').click();

    await expect(page.getByText('Low Stock Alert').first()).toBeVisible();
    await expect(page.getByText(sku).first()).toBeVisible();

    // Mark as read
    await page.locator('li', { hasText: sku }).first().click();
  });
});
