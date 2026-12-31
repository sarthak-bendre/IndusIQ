import { expect, test } from '@playwright/test';

/**
 * One whole purchase in a real browser: 50 pumps need 200 bearings and 120 are in stock, so 80 are bought.
 * Each step is done by the person whose job it is, signed in with their own account.
 * backend/scripts/serve_e2e.py holds the people and the records that it starts from.
 */
const PLANNER = 'sneha.patil';
const OFFICER = 'amol.shinde';
const MANAGER = 'madhuri.kulkarni';
const FINANCE = 'shantanu.deshmukh';
const STOREKEEPER = 'ganesh.jadhav';

/** The day in so many days, as a date field wants it: 2027-01-14. */
const inDays = (days) =>
  new Date(Date.now() + days * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

test('a shortage is bought, delivered in two parts, inspected, and gone', async ({ browser }) => {
  const problems = [];

  /** A page of this person's own, signed in through the login page. */
  async function signIn(person) {
    const context = await browser.newContext();
    const page = await context.newPage();
    page.on('pageerror', (error) => problems.push(`${person}: ${error.message}`));
    page.on('response', (answer) => {
      if (answer.status() >= 500) problems.push(`${person}: ${answer.status()} from ${answer.url()}`);
    });
    await page.goto('/login');
    await field(page, 'Email').fill(`${person}@example.com`);
    await field(page, 'Password').fill(process.env.E2E_PASSWORD);
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
    return page;
  }

  const field = (page, label) => page.getByLabel(label, { exact: true });
  const button = (page, name) => page.getByRole('button', { name, exact: true });
  const title = (page) => page.getByRole('heading', { level: 1 });

  /** Press a button, then the button of the same name in the dialog that opens. */
  async function confirm(page, name) {
    await button(page, name).click();
    await button(page.getByRole('dialog'), name).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
  }

  /** What a table says about the bearing in one of its columns. */
  async function expectCell(page, table, column, text) {
    const region = page.getByRole('region', { name: table });
    const headers = region.getByRole('columnheader');
    await expect(headers.filter({ hasText: new RegExp(`^${column}$`) })).toBeVisible();
    const index = (await headers.allInnerTexts()).indexOf(column);
    await expect(region.getByRole('row', { name: /BRG-6205/ }).getByRole('cell').nth(index)).toHaveText(text);
  }

  const planner = await signIn(PLANNER);
  let planUrl;
  await test.step('The planner plans 50 pumps and sees that 80 bearings are short', async () => {
    await planner.goto('/production/plans/new');
    await field(planner, 'Product').selectOption({ label: 'PMP-50, Krishna water pump' });
    await field(planner, 'How many').fill('50');
    await field(planner, 'Production starts').fill(inDays(14));
    await field(planner, 'Finished by').fill(inDays(21));
    await button(planner, 'Save draft').click();
    await expect(title(planner)).toHaveText('PP-0001');
    await confirm(planner, 'Confirm plan');
    await expectCell(planner, 'Materials', 'Needed', '200 pcs');
    await expectCell(planner, 'Materials', 'Usable', '120 pcs');
    await expectCell(planner, 'Materials', 'Shortage', '80 pcs');
    planUrl = planner.url();
  });

  const officer = await signIn(OFFICER);
  let requisitionUrl;
  await test.step('The officer requests what is short, from a supplier who sells it', async () => {
    await officer.goto('/production/shortages');
    await button(officer, 'Request 80 pcs of BRG-6205').click();
    await expect(field(officer, 'Quantity')).toHaveValue('80');
    const offer = { label: 'Sahyadri Bearings, ₹1,500.00, 5 days' };
    await field(officer, 'Supplier, if you know one').selectOption(offer);
    await expect(field(officer, 'Price per piece')).toHaveValue(/^1500/);
    await button(officer, 'Save draft').click();
    await expect(title(officer)).toHaveText('PR-0001');
    await confirm(officer, 'Submit');
    await expect(button(officer, 'Submit')).toHaveCount(0);
    // Whoever asks for the money must not be the one who agrees to it.
    await expect(button(officer, 'Approve')).toHaveCount(0);
    await expect(button(officer, 'Create order')).toHaveCount(0);
    requisitionUrl = officer.url();
  });

  await test.step('The manager and then Finance approve it', async () => {
    const finance = await signIn(FINANCE);
    await finance.goto(requisitionUrl);
    await expect(title(finance)).toHaveText('PR-0001');
    // It is not their turn yet.
    await expect(button(finance, 'Approve')).toHaveCount(0);

    const manager = await signIn(MANAGER);
    await manager.goto('/procurement/approvals');
    await manager.getByRole('link', { name: 'PR-0001' }).click();
    await button(manager, 'Approve').click();
    await expect(manager.getByRole('dialog')).toContainText('₹1,20,000.00');
    await expect(manager.getByRole('dialog')).toContainText('it goes to the Finance Manager');
    await button(manager.getByRole('dialog'), 'Approve').click();
    await expect(button(manager, 'Approve')).toHaveCount(0);

    await finance.reload();
    await confirm(finance, 'Approve');
    await expect(button(finance, 'Approve')).toHaveCount(0);
  });

  let orderUrl;
  await test.step('The officer orders it', async () => {
    await officer.goto(requisitionUrl);
    await button(officer, 'Create order').click();
    await field(officer, 'Deliver to').selectOption({ label: 'WH-MAIN, Chakan main store' });
    await field(officer, 'Expected on').fill(inDays(5));
    await expect(field(officer, 'Quantity of BRG-6205')).toHaveValue('80');
    await button(officer, 'Save draft').click();
    await expect(title(officer)).toHaveText('PO-0001');
    await confirm(officer, 'Mark as sent');
    await expectCell(officer, 'Materials', 'Ordered', '80 pcs');
    orderUrl = officer.url();
  });

  const storekeeper = await signIn(STOREKEEPER);

  /** Record what arrived, count what is good, and end on the page of the order. */
  async function receive(arrived, accepted, wrong) {
    await storekeeper.goto(orderUrl);
    await button(storekeeper, 'Record a delivery').click();
    await field(storekeeper, 'Quantity of BRG-6205').fill(arrived);
    await button(storekeeper, 'Record delivery').click();
    await field(storekeeper, 'Accepted of BRG-6205').fill(accepted);
    if (wrong) await storekeeper.getByLabel(/^What is wrong/).fill(wrong);
    await button(storekeeper, 'Finish inspection').click();
    await expectCell(storekeeper, 'Materials', 'Added to stock', `${accepted} pcs`);
    await storekeeper.goto(orderUrl);
  }

  await test.step('50 arrive, and 2 of them are rejected', async () => {
    await receive('50', '48', 'Rust on the outer ring');
    await expect(storekeeper.getByText('Partly received')).toBeVisible();
    // Nobody in the store learns what it costs.
    await expect(storekeeper.getByText('₹')).toHaveCount(0);
    await planner.goto(planUrl);
    await expectCell(planner, 'Materials', 'Usable', '168 pcs');
    // The other 32 are still to come, and in time.
    await expectCell(planner, 'Materials', 'Shortage', 'None');
  });

  await test.step('The other 32 arrive, and the order is complete', async () => {
    await receive('32', '32');
    await expect(button(storekeeper, 'Record a delivery')).toHaveCount(0);
  });

  await test.step('Nothing is short any more, so production starts', async () => {
    await planner.goto('/production/shortages');
    await expect(planner.getByText('Nothing is short. Every confirmed plan has what it needs.')).toBeVisible();
    await planner.goto(planUrl);
    await expectCell(planner, 'Materials', 'Usable', '200 pcs');
    await confirm(planner, 'Reserve stock');
    await confirm(planner, 'Start production');
    await expect(planner.getByText('In progress', { exact: true })).toBeVisible();
  });

  expect(problems).toEqual([]);
});
