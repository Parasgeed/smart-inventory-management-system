import { test, expect } from '@playwright/test';
import { FRONTEND_URL, loginViaUI } from './helpers';

test.describe('Explore Demo (NovaMart Retail) Workflow', () => {
  test('launches read-only demo, explores key pages, enforces restrictions, exits, and allows normal login', async ({ page }) => {
    // 1. Visit /login and verify Explore Demo CTA & supporting copy
    await page.goto(`${FRONTEND_URL}/login`);
    const exploreBtn = page.getByRole('button', { name: /explore demo/i });
    await expect(exploreBtn).toBeVisible();
    await expect(
      page.getByText(/explore a sample business workspace\. no signup required\./i)
    ).toBeVisible();

    // 2. Click Explore Demo and verify Dashboard + persistent DemoBanner
    await exploreBtn.click();
    await expect(page).toHaveURL(`${FRONTEND_URL}/`);

    const demoBanner = page.getByRole('region', { name: /demo workspace notice/i });
    await expect(demoBanner).toBeVisible();
    await expect(demoBanner).toContainText(/sample data in read-only mode/i);
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();

    // 3. Browse Products and verify mutation button triggers restricted toast
    await page.goto(`${FRONTEND_URL}/products`);
    await expect(demoBanner).toBeVisible();
    await expect(page.getByRole('main').getByRole('heading', { name: /products/i })).toBeVisible();

    const addProductBtn = page.getByRole('button', { name: /add product/i });
    await expect(addProductBtn).toBeVisible();
    await expect(addProductBtn).toHaveAttribute('aria-disabled', 'true');
    await expect(addProductBtn).toHaveAttribute('title', 'Create a free account to use this feature.');
    await addProductBtn.click({ force: true });

    const restrictedToast = page.locator('#demo-restricted-toast');
    await expect(restrictedToast).toBeVisible();
    await expect(restrictedToast).toContainText('Create a free account to use this feature.');

    // 4. Browse Sales, Invoices, Reports
    for (const [path, headingRegex] of [
      ['/sales', /sales/i],
      ['/invoices', /invoices/i],
      ['/reports', /reports/i],
    ] as const) {
      await page.goto(`${FRONTEND_URL}${path}`);
      await expect(demoBanner).toBeVisible();
      await expect(page.getByRole('main').getByRole('heading', { name: headingRegex }).first()).toBeVisible();
    }

    // Open Notification Bell dropdown and verify sample notifications render
    const unreadBadge = page.locator('.bg-red-500').first();
    await expect(unreadBadge).toBeVisible();
    await unreadBadge.locator('..').click();
    await expect(page.getByRole('heading', { name: 'Notifications' })).toBeVisible();

    // 5. Navigate to Forecasting and run a forecast simulation
    await page.goto(`${FRONTEND_URL}/forecasting`);
    await expect(demoBanner).toBeVisible();
    await expect(page.getByRole('heading', { name: /forecast/i }).first()).toBeVisible();

    const runForecastBtn = page.getByRole('button', { name: /run forecast|generate forecast|forecast/i }).first();
    if (await runForecastBtn.isVisible()) {
      await runForecastBtn.click();
      await page.waitForLoadState('networkidle');
    }

    // 6. Click Exit Demo and verify redirect back to /login
    await demoBanner.getByRole('button', { name: /exit demo/i }).click();
    await expect(page).toHaveURL(/\/login/);
    await expect(demoBanner).toBeHidden();

    // 7. Verify normal owner login still works seamlessly
    await loginViaUI(page);
    await expect(demoBanner).toBeHidden();
  });
});
