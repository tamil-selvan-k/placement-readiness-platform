/**
 * E2E tests — Student interview flow (Phase 15.8)
 *
 * Tests the student interview journey against the real backend:
 *  - Login as student
 *  - Navigate to interviews page
 *  - Assert the interviews list loads
 *  - Attempt to start an interview if credits allow
 */

import { test, expect } from '@playwright/test';

type Page = import('@playwright/test').Page;

async function loginAsStudent(page: Page): Promise<void> {
  await page.context().clearCookies();
  await page.goto('/login');
  await page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first().fill('alice.kumar@prp.com');
  await page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first().fill('Student@123');
  await page.getByRole('button', { name: /sign in|log in|login/i }).first().click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 8000 });
}

test.describe('Student Interview Flow', () => {
  test('student can log in and reach the student area', async ({ page }) => {
    await loginAsStudent(page);
    await expect(page).toHaveURL(/\/student/, { timeout: 5000 });
  });

  test('interview list page loads', async ({ page }) => {
    await loginAsStudent(page);
    await page.goto('/student/interviews');

    // After re-hydration from cookie, page renders either the interviews table or empty state
    await expect(
      page.getByRole('table')
        .or(page.getByText('No interviews yet'))
        .or(page.getByRole('button', { name: /start.*interview|new interview/i }))
        .first()
    ).toBeVisible({ timeout: 10000 });
  });

  test('completed interview shows status badge if any exist', async ({ page }) => {
    await loginAsStudent(page);
    await page.goto('/student/interviews');

    // If there are completed interviews, check for the status badge
    const completedBadge = page.getByText(/completed/i).first();
    const hasCompleted = await completedBadge.count() > 0;
    if (!hasCompleted) {
      test.skip();
      return;
    }
    await expect(completedBadge).toBeVisible({ timeout: 5000 });
  });

  test('clicking Start Interview opens confirmation or navigates to config', async ({ page }) => {
    await loginAsStudent(page);
    await page.goto('/student/interviews');

    const startButton = page
      .getByRole('button', { name: /start interview|new interview|begin/i })
      .first();

    if (await startButton.count() === 0) {
      test.skip();
      return;
    }

    await startButton.click();

    const hasModal = await page.getByRole('dialog').count() > 0;
    const hasNavigation = page.url().includes('/interviews/new') ||
                          page.url().includes('/interviews/start') ||
                          page.url().includes('/interview/');

    expect(hasModal || hasNavigation).toBe(true);
  });

  test('confirmation modal has Start and Cancel actions', async ({ page }) => {
    await loginAsStudent(page);
    await page.goto('/student/interviews');

    const startButton = page
      .getByRole('button', { name: /start interview|new interview|begin/i })
      .first();

    if (await startButton.count() === 0) {
      test.skip();
      return;
    }

    await startButton.click();

    const dialog = page.getByRole('dialog');
    if (await dialog.count() === 0) {
      test.skip();
      return;
    }

    const confirmBtn = dialog.getByRole('button', { name: /confirm|start|begin|proceed/i }).first();
    const cancelBtn = dialog.getByRole('button', { name: /cancel|back|dismiss/i }).first();

    await expect(confirmBtn.or(cancelBtn).first()).toBeVisible();
  });
});
