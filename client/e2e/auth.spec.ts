/**
 * E2E tests — Authentication flow (Phase 15.8)
 *
 * Tests the login journey against the real backend:
 *  - Navigate to /login
 *  - Fill in credentials and submit
 *  - Assert redirect away from /login
 *  - Assert navbar displays the user's name
 */

import { test, expect } from '@playwright/test';

test.describe('Authentication', () => {
  test('navigates to /login and renders the login form', async ({ page }) => {
    await page.goto('/login');

    await expect(page.locator('form')).toBeVisible();

    const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
    await expect(emailInput).toBeVisible();

    const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
    await expect(passwordInput).toBeVisible();

    const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();
    await expect(submitButton).toBeVisible();
  });

  test('redirects to dashboard after successful login', async ({ page }) => {
    await page.context().clearCookies();
    await page.goto('/login');

    await page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first().fill('trainer@prp.com');
    await page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first().fill('Trainer@123');
    await page.getByRole('button', { name: /sign in|log in|login/i }).first().click();

    await expect(page).not.toHaveURL(/\/login/, { timeout: 8000 });
    await expect(page).toHaveURL(/\/(trainer|student|admin)/, { timeout: 8000 });
  });

  test('shows error message on invalid credentials', async ({ page }) => {
    await page.goto('/login');

    await page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first().fill('wrong@test.local');
    await page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first().fill('wrongpassword');
    await page.getByRole('button', { name: /sign in|log in|login/i }).first().click();

    await expect(page).toHaveURL(/\/login/, { timeout: 5000 });

    const errorMessage = page.getByRole('alert').or(
      page.getByText(/invalid|incorrect|failed|error/i)
    ).first();
    await expect(errorMessage).toBeVisible({ timeout: 5000 });
  });

  test('displays user name in navbar after login', async ({ page }) => {
    await page.context().clearCookies();
    await page.goto('/login');

    await page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first().fill('trainer@prp.com');
    await page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first().fill('Trainer@123');
    await page.getByRole('button', { name: /sign in|log in|login/i }).first().click();

    await expect(page).not.toHaveURL(/\/login/, { timeout: 8000 });

    // The header must display the logged-in user's display name (real backend: "Demo Trainer")
    await expect(page.locator('header')).toContainText('Demo Trainer', { timeout: 5000 });
  });
});
