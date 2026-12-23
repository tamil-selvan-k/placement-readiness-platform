/**
 * E2E tests — Trainer group management flow (Phase 15.8)
 *
 * Tests the trainer journey against the real backend:
 *  - Login as trainer
 *  - Navigate to sessions/groups page
 *  - Assert the page loads without errors
 *  - Attempt to create a group if the UI allows it
 */

import { test, expect } from '@playwright/test';

type Page = import('@playwright/test').Page;

async function loginAsTrainer(page: Page): Promise<void> {
  // Clear cookies so retries start clean (retries reuse the same browser context).
  await page.context().clearCookies();
  await page.goto('/login');
  await page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first().fill('trainer@prp.com');
  await page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first().fill('Trainer@123');
  await page.getByRole('button', { name: /sign in|log in|login/i }).first().click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 8000 });
}

test.describe('Trainer Group Management', () => {
  test('trainer can log in and reach the trainer area', async ({ page }) => {
    await loginAsTrainer(page);
    await expect(page).toHaveURL(/\/trainer/, { timeout: 5000 });
  });

  test('trainer dashboard loads without errors', async ({ page }) => {
    await loginAsTrainer(page);
    // The AppLayout top <header> is always visible (the sidebar nav is md:hidden on mobile).
    await expect(page.locator('header').first()).toBeVisible({ timeout: 5000 });
  });

  test('sessions page loads', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/trainer/sessions');
    // After re-hydration from cookie, page renders either the sessions table or empty state
    await expect(
      page.getByRole('table')
        .or(page.getByText('No sessions'))
        .or(page.getByRole('button', { name: /new session/i }))
        .first()
    ).toBeVisible({ timeout: 10000 });
  });

  test('trainer can create a new group if the UI allows it', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/trainer/sessions');

    const createButton = page
      .getByRole('button', { name: /create group|new group|add group/i })
      .first();

    if (await createButton.count() === 0) {
      test.skip();
      return;
    }

    await createButton.click();

    const nameInput = page.getByLabel(/name/i).or(page.locator('input[name="name"]')).first();
    await expect(nameInput).toBeVisible({ timeout: 3000 });
    // Unique name prevents accumulation of identical rows across runs.
    // No delete endpoint exists; periodic manual cleanup of E2E_ rows is needed.
    const groupName = `E2E_${Date.now()}`;
    await nameInput.fill(groupName);

    const submitButton = page.getByRole('button', { name: /create|save|submit|confirm/i }).last();
    await submitButton.click();

    await expect(page.getByText(groupName)).toBeVisible({ timeout: 5000 });
  });
});
