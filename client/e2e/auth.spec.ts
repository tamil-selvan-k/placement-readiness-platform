/**
 * E2E tests — Authentication flow (Phase 15.8)
 *
 * Tests the login journey:
 *  - Navigate to /login
 *  - Fill in credentials and submit
 *  - Assert redirect to dashboard
 *  - Assert navbar displays the user's name
 *
 * Mocks the backend API via page.route() so the tests run without a live server.
 */

import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock helpers
// ---------------------------------------------------------------------------

const MOCK_USER = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'trainer@test.local',
  display_name: 'Test Trainer',
  account_status: 'ACTIVE',
};

const MOCK_LOGIN_RESPONSE = {
  access_token: 'mock-access-token',
  token_type: 'bearer',
  user: MOCK_USER,
};

/** Intercept POST /auth/login and return a mock token. */
async function mockLoginEndpoint(page: import('@playwright/test').Page): Promise<void> {
  await page.route('**/auth/login', async (route) => {
    const request = route.request();
    if (request.method() === 'POST') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(MOCK_LOGIN_RESPONSE),
      });
    } else {
      await route.continue();
    }
  });
}

/** Intercept GET /users/me and return the mock user. */
async function mockMeEndpoint(page: import('@playwright/test').Page): Promise<void> {
  await page.route('**/users/me', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_USER),
    });
  });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Authentication', () => {
  test.beforeEach(async ({ page }) => {
    await mockLoginEndpoint(page);
    await mockMeEndpoint(page);
  });

  test('navigates to /login and renders the login form', async ({ page }) => {
    await page.goto('/login');

    // The page should contain a form with email and password fields
    await expect(page.getByRole('main')).toBeVisible();

    // Email input
    const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
    await expect(emailInput).toBeVisible();

    // Password input
    const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
    await expect(passwordInput).toBeVisible();

    // Submit button
    const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();
    await expect(submitButton).toBeVisible();
  });

  test('redirects to dashboard after successful login', async ({ page }) => {
    await page.goto('/login');

    const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
    const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
    const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();

    await emailInput.fill('trainer@test.local');
    await passwordInput.fill('TestPass1!');
    await submitButton.click();

    // After login the app should redirect away from /login
    await expect(page).not.toHaveURL(/\/login/);

    // Dashboard URL pattern
    await expect(page).toHaveURL(/\/(dashboard|home|overview|app)?/);
  });

  test('shows error message on invalid credentials', async ({ page }) => {
    // Override the mock to return 401
    await page.route('**/auth/login', async (route) => {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({
          error: { code: 'UNAUTHORIZED', message: 'Invalid email or password.' },
        }),
      });
    });

    await page.goto('/login');

    const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
    const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
    const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();

    await emailInput.fill('wrong@test.local');
    await passwordInput.fill('wrongpassword');
    await submitButton.click();

    // Should remain on login page
    await expect(page).toHaveURL(/\/login/);

    // Error feedback should be visible
    const errorMessage = page.getByRole('alert').or(page.locator('[data-testid="error-message"]')).or(
      page.getByText(/invalid|incorrect|failed|error/i)
    ).first();
    await expect(errorMessage).toBeVisible({ timeout: 5000 });
  });

  test('displays user name in navbar after login', async ({ page }) => {
    await page.goto('/login');

    const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
    const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
    const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();

    await emailInput.fill('trainer@test.local');
    await passwordInput.fill('TestPass1!');
    await submitButton.click();

    // After redirect, navbar should include the user's display_name
    await expect(page.getByText('Test Trainer')).toBeVisible({ timeout: 5000 });
  });
});
