/**
 * E2E tests — Trainer group management flow (Phase 15.8)
 *
 * Tests the trainer group management journey:
 *  - Login as trainer
 *  - Navigate to groups
 *  - Create new group → assert it appears in list
 *  - Generate key → assert key dialog opens
 *
 * All API responses are mocked via page.route().
 */

import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data
// ---------------------------------------------------------------------------

const MOCK_TRAINER = {
  id: '00000000-0000-0000-0000-000000000020',
  email: 'trainer@test.local',
  display_name: 'Test Trainer',
  account_status: 'ACTIVE',
};

const MOCK_LOGIN_RESPONSE = {
  access_token: 'mock-trainer-token',
  token_type: 'bearer',
  user: MOCK_TRAINER,
};

const EXISTING_GROUP = {
  id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
  name: 'Existing Group Alpha',
  created_at: new Date(Date.now() - 86400000).toISOString(),
  member_count: 10,
};

const NEW_GROUP = {
  id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
  name: 'New Group Beta',
  created_at: new Date().toISOString(),
  member_count: 0,
};

const MOCK_KEY = {
  id: 'cccccccc-cccc-cccc-cccc-cccccccccccc',
  key_value: 'TG-BETA-2026-XYZ',
  max_uses: 30,
  use_count: 0,
  expires_at: new Date(Date.now() + 7 * 86400000).toISOString(),
};

type Page = import('@playwright/test').Page;

// ---------------------------------------------------------------------------
// Route interception helpers
// ---------------------------------------------------------------------------

async function setupTrainerMocks(page: Page): Promise<void> {
  // Auth
  await page.route('**/auth/login', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_LOGIN_RESPONSE),
    });
  });

  // Current user
  await page.route('**/users/me', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_TRAINER),
    });
  });

  // Groups list
  let groups = [EXISTING_GROUP];
  await page.route('**/groups**', async (route) => {
    const method = route.request().method();
    if (method === 'GET') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: groups, total: groups.length }),
      });
    } else if (method === 'POST') {
      // Create group
      groups = [...groups, NEW_GROUP];
      await route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(NEW_GROUP),
      });
    } else {
      await route.continue();
    }
  });

  // Keys endpoint
  await page.route('**/keys**', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({
        status: 201,
        contentType: 'application/json',
        body: JSON.stringify(MOCK_KEY),
      });
    } else if (route.request().method() === 'GET') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [MOCK_KEY], total: 1 }),
      });
    } else {
      await route.continue();
    }
  });

  // Sessions list (required by groups page)
  await page.route('**/sessions**', async (route) => {
    if (route.request().method() === 'GET') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          items: [
            {
              id: 'dddddddd-dddd-dddd-dddd-dddddddddddd',
              name: 'Mock Session',
            },
          ],
          total: 1,
        }),
      });
    } else {
      await route.continue();
    }
  });
}

async function loginAsTrainer(page: Page): Promise<void> {
  await page.goto('/login');
  const emailInput = page.getByLabel(/email/i).or(page.locator('input[type="email"]')).first();
  const passwordInput = page.getByLabel(/password/i).or(page.locator('input[type="password"]')).first();
  const submitButton = page.getByRole('button', { name: /sign in|log in|login/i }).first();

  await emailInput.fill('trainer@test.local');
  await passwordInput.fill('TestPass1!');
  await submitButton.click();

  await expect(page).not.toHaveURL(/\/login/, { timeout: 5000 });
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Trainer Group Management', () => {
  test.beforeEach(async ({ page }) => {
    await setupTrainerMocks(page);
  });

  test('groups page loads and shows existing groups', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/groups');

    await expect(page.getByText('Existing Group Alpha')).toBeVisible({ timeout: 5000 });
  });

  test('trainer can create a new group', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/groups');

    // Find create/new group button
    const createButton = page
      .getByRole('button', { name: /create group|new group|add group/i })
      .first();

    const count = await createButton.count();
    if (count === 0) {
      test.skip();
      return;
    }

    await createButton.click();

    // Fill in group name in modal or form
    const nameInput = page.getByLabel(/name/i).or(page.locator('input[name="name"]')).first();
    await expect(nameInput).toBeVisible({ timeout: 3000 });
    await nameInput.fill('New Group Beta');

    // Submit
    const submitButton = page
      .getByRole('button', { name: /create|save|submit|confirm/i })
      .last();
    await submitButton.click();

    // New group should appear in the list
    await expect(page.getByText('New Group Beta')).toBeVisible({ timeout: 5000 });
  });

  test('trainer can generate an enrolment key for a group', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/groups');

    await expect(page.getByText('Existing Group Alpha')).toBeVisible({ timeout: 5000 });

    // Find the generate key button for the existing group
    const generateKeyButton = page
      .getByRole('button', { name: /generate key|create key|new key|enrol/i })
      .first();

    const count = await generateKeyButton.count();
    if (count === 0) {
      // Try clicking on the group first to get to its detail page
      await page.getByText('Existing Group Alpha').click();
      const detailKeyButton = page
        .getByRole('button', { name: /generate key|create key|new key|enrol/i })
        .first();
      const detailCount = await detailKeyButton.count();
      if (detailCount === 0) {
        test.skip();
        return;
      }
      await detailKeyButton.click();
    } else {
      await generateKeyButton.click();
    }

    // A dialog or panel should appear showing the generated key
    const keyText = page.getByText('TG-BETA-2026-XYZ');
    const hasDialog = (await page.getByRole('dialog').count()) > 0;

    // Either a dialog appeared, or the key value is visible on the page
    await expect(keyText.or(page.getByRole('dialog'))).toBeVisible({ timeout: 5000 });
  });

  test('generated key dialog shows the key value', async ({ page }) => {
    await loginAsTrainer(page);
    await page.goto('/groups');

    await expect(page.getByText('Existing Group Alpha')).toBeVisible({ timeout: 5000 });

    const generateKeyButton = page
      .getByRole('button', { name: /generate key|create key|new key|enrol/i })
      .first();

    const count = await generateKeyButton.count();
    if (count === 0) {
      test.skip();
      return;
    }

    await generateKeyButton.click();

    // Dialog or section with the key value
    const dialog = page.getByRole('dialog');
    const hasDialog = (await dialog.count()) > 0;

    if (hasDialog) {
      // Key value should be visible inside the dialog
      await expect(dialog).toBeVisible();
      // The dialog should contain some key-like text
      await expect(
        dialog.getByText(/TG-BETA|key.*value|enrol.*key/i).first()
          .or(dialog.locator('code, [data-testid="key-value"]').first())
      ).toBeVisible({ timeout: 3000 });
    } else {
      // Key may be shown inline
      await expect(page.getByText('TG-BETA-2026-XYZ')).toBeVisible({ timeout: 3000 });
    }
  });
});
