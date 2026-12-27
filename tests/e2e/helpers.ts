import { APIRequestContext, Page, expect } from '@playwright/test';

export const FRONTEND_URL = process.env.FRONTEND_URL || 'http://localhost:5173';
export const API_URL = process.env.E2E_API_URL || 'http://127.0.0.1:8000/api/v1';

export const E2E_USER_EMAIL = process.env.E2E_USER_EMAIL || 'e2e-owner@example.com';
export const E2E_USER_PASSWORD = process.env.E2E_USER_PASSWORD || 'E2eStrongPass1!';

/** Log in through the real /login UI form and wait for the Dashboard heading. */
export async function loginViaUI(page: Page): Promise<void> {
  await page.goto(`${FRONTEND_URL}/login`);
  await page.fill('input[type="email"]', E2E_USER_EMAIL);
  await page.fill('input[type="password"]', E2E_USER_PASSWORD);
  await page.click('button[type="submit"]');
  await expect(page).toHaveURL(`${FRONTEND_URL}/`);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
}

/** Log in via JSON API endpoint and return the access token. */
export async function loginViaAPI(request: APIRequestContext): Promise<string> {
  const res = await request.post(`${API_URL}/auth/login/json`, {
    data: { email: E2E_USER_EMAIL, password: E2E_USER_PASSWORD },
  });
  expect(res.ok(), `API login failed with status ${res.status()}`).toBeTruthy();
  const body = await res.json();
  expect(body.access_token).toBeTruthy();
  return body.access_token as string;
}

/** Create a syntactically valid JWT with a future exp for mocked-route E2E tests. */
export function buildMockJwt(payloadOverrides: Record<string, unknown> = {}): string {
  const encode = (obj: Record<string, unknown>) =>
    Buffer.from(JSON.stringify(obj)).toString('base64url');
  const header = { alg: 'HS256', typ: 'JWT' };
  const payload = {
    sub: 'admin@example.com',
    user_id: 1,
    org_id: 1,
    role_id: 1,
    role: 'owner',
    token_version: 0,
    type: 'access',
    iat: Math.floor(Date.now() / 1000),
    exp: Math.floor(Date.now() / 1000) + 3600,
    ...payloadOverrides,
  };
  return `${encode(header)}.${encode(payload)}.mock-signature`;
}
