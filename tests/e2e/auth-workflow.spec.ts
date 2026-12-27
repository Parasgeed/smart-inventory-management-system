import { test, expect } from '@playwright/test';
import { E2E_USER_EMAIL, E2E_USER_PASSWORD, FRONTEND_URL, loginViaUI } from './helpers';

test.describe('Authentication E2E Workflow', () => {
  test('should reject invalid credentials and allow login + logout', async ({ page }) => {
    await page.goto(`${FRONTEND_URL}/login`);

    // 1. Invalid password shows error alert and stays on /login
    await page.fill('input[type="email"]', E2E_USER_EMAIL);
    await page.fill('input[type="password"]', 'WrongPassword99!');
    await page.click('button[type="submit"]');
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page).toHaveURL(/\/login/);

    // 2. Valid login lands on Dashboard
    await page.fill('input[type="password"]', E2E_USER_PASSWORD);
    await page.click('button[type="submit"]');
    await expect(page).toHaveURL(`${FRONTEND_URL}/`);
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();

    // 3. Open User Profile Menu and sign out
    await page.getByRole('button', { name: /account menu/i }).click();
    await expect(page.getByRole('menu')).toBeVisible();
    await page.getByRole('menuitem', { name: /sign out/i }).click();

    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole('heading', { name: /sign in/i })).toBeVisible();
  });

  test('should redirect authenticated user away from /login to dashboard', async ({ page }) => {
    await loginViaUI(page);
    await page.goto(`${FRONTEND_URL}/login`);
    await expect(page).toHaveURL(`${FRONTEND_URL}/`);
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  });
});
