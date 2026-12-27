import { test, expect } from '@playwright/test';
import { API_URL, FRONTEND_URL, loginViaAPI, loginViaUI } from './helpers';

test.describe('Invoice Management E2E Workflow', () => {
  let token = '';
  let uniqueId = '';
  let productId = 0;
  let supplierId = 0;
  let categoryId = 0;

  test.beforeEach(async ({ request, page }, testInfo) => {
    uniqueId = `${Date.now()}${testInfo.workerIndex}`;
    token = await loginViaAPI(request);

    // Seed isolated supplier, category, and product via API so this test is self-contained
    const supRes = await request.post(`${API_URL}/suppliers/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        name: `Inv Sup ${uniqueId}`,
        phone: `8${uniqueId}`.slice(0, 10),
        email: `invsup${uniqueId}@example.com`,
      },
    });
    expect(supRes.ok()).toBeTruthy();
    supplierId = (await supRes.json()).id;

    const catRes = await request.post(`${API_URL}/categories/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { name: `Inv Cat ${uniqueId}`, description: 'Invoice E2E' },
    });
    expect(catRes.ok()).toBeTruthy();
    categoryId = (await catRes.json()).id;

    const prodRes = await request.post(`${API_URL}/products/`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        name: `Inv Prod ${uniqueId}`,
        sku: `ISKU-${uniqueId}`,
        barcode: `IBAR-${uniqueId}`,
        description: 'Product for invoice workflow',
        cost_price: 50,
        selling_price: 100,
        reorder_level: 2,
        quantity: 20,
        category_id: categoryId,
        supplier_id: supplierId,
      },
    });
    expect(prodRes.ok()).toBeTruthy();
    productId = (await prodRes.json()).id;

    await loginViaUI(page);
  });

  test.afterEach(async ({ request }) => {
    if (token && (productId || supplierId || categoryId)) {
      await request.post(`${API_URL}/test-cleanup/teardown`, {
        headers: { Authorization: `Bearer ${token}` },
        data: {
          product_id: productId || undefined,
          supplier_id: supplierId || undefined,
          category_id: categoryId || undefined,
          unique_id: uniqueId,
        },
      });
    }
  });

  test('End-to-End Invoice Generation & Payment Workflow', async ({ page }) => {
    const pkgNumber = `PKG-${uniqueId}`;
    const txnId = `TXN-${uniqueId}`;

    // 1. Create a Sales Order
    await page.goto(`${FRONTEND_URL}/sales`);
    await page.getByRole('button', { name: 'New Order' }).click();
    await page.locator('select:has(option:has-text("Select Product"))').first().selectOption({ value: String(productId) });
    await page.getByRole('spinbutton').first().fill('2');
    await page.getByRole('button', { name: 'Create Draft Order' }).click();

    // 2. Open the created order
    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();

    // 3. Pack Order
    await page.getByRole('button', { name: 'Pack Order' }).click();
    await page.getByPlaceholder('PKG-001').fill(pkgNumber);
    await page.getByRole('button', { name: 'Confirm Packing' }).click();
    await expect(page.getByRole('heading', { name: 'Pack Order' })).toBeHidden();

    // 4. Ship Order
    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Ship Order (Deduct Stock)' }).click();
    await page.getByPlaceholder('FedEx, Delhivery...').fill('FedEx');
    await page.getByPlaceholder('TRK-987654321').fill(`TRK-${uniqueId}`);
    await page.getByRole('button', { name: 'Dispatch & Deduct Stock' }).click();
    await expect(page.getByRole('heading', { name: 'Ship Order' })).toBeHidden();

    // 5. Re-open drawer & Generate Invoice
    await page.getByRole('row', { name: 'Walk-in Customer' }).first().click();
    await page.getByRole('button', { name: 'Generate Invoice' }).click();

    await expect(page).toHaveURL(/\/invoices\/\d+/);
    await expect(page.getByText('DRAFT')).toBeVisible();

    // 6. Send Invoice
    await page.getByRole('button', { name: 'Send Invoice' }).click();
    await expect(page.getByText('SENT')).toBeVisible();

    // 7. Record Payment
    await page.getByRole('button', { name: 'Record Payment' }).click();
    await page.getByPlaceholder('Txn ID').fill(txnId);
    await page.locator('form button[type="submit"]', { hasText: 'Record Payment' }).click();

    // 8. Verify Status is PAID
    await expect(page.getByText('PAID')).toBeVisible();
  });
});
