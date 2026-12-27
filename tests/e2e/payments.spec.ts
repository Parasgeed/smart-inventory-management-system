import { test, expect } from '@playwright/test';
import { FRONTEND_URL, buildMockJwt } from './helpers';

test.describe('Payments Feature E2E', () => {
  test('should navigate to payments page and verify mocked payment records', async ({ page }) => {
    const mockToken = buildMockJwt({
      sub: 'admin@example.com',
      user_id: 1,
      org_id: 1,
      role_id: 1,
      role: 'owner',
    });
    const mockUser = {
      id: 1,
      username: 'e2e_owner',
      full_name: 'E2E Owner',
      email: 'admin@example.com',
      role_id: 1,
      role_name: 'owner',
      organization_id: 1,
      organization_name: 'E2E Test Workspace',
      organization_slug: 'e2e-test-workspace',
      is_active: true,
      email_verified: true,
    };

    // Mock backend API calls for isolated UI payment verification
    await page.route('**/api/v1/**', async (route, request) => {
      const url = request.url();
      if (url.includes('/auth/me')) {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(mockUser),
        });
      } else if (url.includes('/payments/')) {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify([
            {
              id: 1,
              invoice_id: 101,
              payment_date: new Date().toISOString(),
              payment_method: 'Credit Card',
              payment_reference: 'TXN-12345',
              amount: 150.0,
            },
          ]),
        });
      } else if (url.includes('/dashboard/summary')) {
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({}) });
      } else if (url.includes('/settings/public')) {
        await route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify({ org_name: 'E2E Test Workspace', currency_symbol: '₹' }),
        });
      } else {
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) });
      }
    });

    // Inject a syntactically valid, unexpired JWT matching AuthContext validation
    await page.addInitScript(
      ({ token, user }) => {
        localStorage.setItem('token', token);
        localStorage.setItem('refresh_token', 'mock-refresh-token');
        localStorage.setItem('user', JSON.stringify(user));
      },
      { token: mockToken, user: mockUser }
    );

    await page.goto(`${FRONTEND_URL}/`);

    const paymentsLink = page.locator('nav').getByRole('link', { name: 'Payments' });
    await expect(paymentsLink).toBeVisible();
    await paymentsLink.click();

    await expect(page).toHaveURL(/\/payments/);
    await expect(page.getByRole('main').getByRole('heading', { name: 'Payments' })).toBeVisible();
    await expect(page.locator('table')).toBeVisible();
    await expect(page.getByText('TXN-12345')).toBeVisible();
    await expect(page.getByText('150.00')).toBeVisible();
  });
});
