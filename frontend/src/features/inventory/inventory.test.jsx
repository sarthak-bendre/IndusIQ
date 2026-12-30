import { focusManager } from '@tanstack/react-query';
import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { error, fakeApi, openApp, session } from '../../test/fakeApi.js';

const person = (role, permissions) => ({
  user_id: 9,
  name: 'Ganesh Jadhav',
  email: 'ganesh@example.com',
  role_name: role,
  permissions,
});
const STORE = person('Store/Warehouse Executive', ['stock.view', 'stock.move']);
const PLANNER = person('Production Planner', ['stock.view']);

const BALANCE = {
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  unit: 'pcs',
  warehouse_id: 1,
  warehouse_code: 'WH-FAST',
  warehouse_name: 'Small parts store',
  warehouse_is_active: true,
  quantity_on_hand: '80',
  quantity_reserved: '0',
  quantity_available: '80',
};
const EMPTY = { ...BALANCE, warehouse_id: 2, warehouse_code: 'WH-PROD', quantity_on_hand: '0', quantity_available: '0' };
const WAREHOUSES = [
  { warehouse_id: 1, warehouse_code: 'WH-FAST', warehouse_name: 'Small parts store' },
  { warehouse_id: 2, warehouse_code: 'WH-PROD', warehouse_name: 'Production line store' },
];
const page = (...items) => [200, { items, total: items.length, page: 1, page_size: 25 }];
const DONE = [201, { movements: [] }];

const api = (user, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    'GET /inventory': page(BALANCE, EMPTY),
    'GET /warehouses': page(...WAREHOUSES),
    'GET /materials': page({ material_id: 3, material_code: 'BRG-6205', material_name: 'Ball bearing 6205', unit: 'pcs' }),
    ...changes,
  });
const sent = (requests, name) => requests.filter((request) => request.name === name);

const user = userEvent.setup();
const click = async (name) => user.click(await screen.findByRole('button', { name }));
const inDialog = async () => within(await screen.findByRole('dialog'));
const isClosed = () => waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

afterEach(() => {
  cleanup();
  endSession();
});

test('a planner sees stock but no way to change it', async () => {
  api(PLANNER);
  openApp('/inventory');
  expect(await screen.findByText('80 pcs')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /receive|issue|transfer|count/i })).not.toBeInTheDocument();
});

test('what is used up can be counted, but not issued or transferred', async () => {
  api(STORE);
  openApp('/inventory');
  expect(await screen.findByRole('button', { name: 'Count BRG-6205 in WH-PROD' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Issue BRG-6205 in WH-FAST' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Issue BRG-6205 in WH-PROD' })).not.toBeInTheDocument();
});

test('a retry sends the same key, and the next issue a new one', async () => {
  const answers = [error(409, 'not_enough_stock', 'x', { quantity: 'Only 80 pcs available in WH-FAST.' }), DONE, DONE];
  const requests = api(STORE, { 'POST /inventory/issues': () => answers.shift() });
  openApp('/inventory');

  await click('Issue BRG-6205 in WH-FAST');
  let dialog = await inDialog();
  await user.click(dialog.getByRole('button', { name: 'Issue stock' }));
  expect(await dialog.findByText('Enter a reason')).toBeInTheDocument();
  expect(sent(requests, 'POST /inventory/issues')).toHaveLength(0);

  await user.type(dialog.getByLabelText('Quantity'), '90');
  await user.type(dialog.getByLabelText('Reason'), 'Used in production');
  await user.click(dialog.getByRole('button', { name: 'Issue stock' }));
  expect(await dialog.findByText('Only 80 pcs available in WH-FAST.')).toBeInTheDocument();
  await user.clear(dialog.getByLabelText('Quantity'));
  await user.type(dialog.getByLabelText('Quantity'), '8');
  await user.click(dialog.getByRole('button', { name: 'Issue stock' }));
  await isClosed();

  await click('Issue BRG-6205 in WH-FAST');
  dialog = await inDialog();
  await user.type(dialog.getByLabelText('Quantity'), '1');
  await user.type(dialog.getByLabelText('Reason'), 'Scrapped');
  await user.click(dialog.getByRole('button', { name: 'Issue stock' }));
  await isClosed();

  const [first, second, third] = sent(requests, 'POST /inventory/issues');
  expect(second.body).toEqual({
    material_id: 3,
    warehouse_id: 1,
    quantity: '8',
    reason: 'Used in production',
    reference: null,
  });
  expect(first.requestKey.length).toBeGreaterThan(8);
  expect(second.requestKey).toBe(first.requestKey);
  expect(third.requestKey).not.toBe(first.requestKey);
});

test('a count is compared with the number the person saw, even if the list reloads', async () => {
  let current = BALANCE;
  const requests = api(STORE, {
    'GET /inventory': () => page(current),
    'POST /inventory/adjustments': error(409, 'stock_changed', 'Stock changed while you were counting.'),
  });
  openApp('/inventory');
  await click('Count BRG-6205 in WH-FAST');
  const dialog = await inDialog();

  current = { ...BALANCE, quantity_on_hand: '75', quantity_available: '75' };
  act(() => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
  });
  expect(await screen.findByText('75 pcs')).toBeInTheDocument();
  expect(dialog.getByText(/IndusIQ shows 80 pcs in WH-FAST/)).toBeInTheDocument();

  await user.type(dialog.getByLabelText('Counted quantity'), '78');
  await user.type(dialog.getByLabelText('Reason'), 'Regular count');
  await user.click(dialog.getByRole('button', { name: 'Save count' }));
  expect(await dialog.findByText('Stock changed while you were counting.')).toBeInTheDocument();
  expect(sent(requests, 'POST /inventory/adjustments')[0].body).toMatchObject({
    counted_quantity: '78',
    expected_quantity: '80',
  });
});

test('stock is received by code, and transferred only to another warehouse', async () => {
  const requests = api(STORE, { 'POST /inventory/receipts': DONE, 'POST /inventory/transfers': DONE });
  openApp('/inventory');

  await click('Receive stock');
  let dialog = await inDialog();
  await user.type(dialog.getByLabelText('Material'), 'brg-6205');
  await dialog.findByText('Ball bearing 6205', { selector: 'p' });
  await user.selectOptions(dialog.getByLabelText('Warehouse'), 'WH-PROD, Production line store');
  await user.type(dialog.getByLabelText('Quantity'), '1,000');
  await user.type(dialog.getByLabelText('Reason'), 'Opening stock');
  await user.type(dialog.getByLabelText('Document number, if there is one'), 'Challan 118');
  await user.click(dialog.getByRole('button', { name: 'Receive stock' }));
  await isClosed();
  expect(sent(requests, 'POST /inventory/receipts')[0].body).toEqual({
    material_id: 3,
    warehouse_id: 2,
    quantity: '1000',
    reason: 'Opening stock',
    reference: 'Challan 118',
  });

  await click('Transfer BRG-6205 in WH-FAST');
  dialog = await inDialog();
  const choices = within(dialog.getByLabelText('To warehouse')).getAllByRole('option');
  expect(choices.map((option) => option.textContent)).toEqual([
    'Choose a warehouse',
    'WH-PROD, Production line store',
  ]);
});

test('movements say what happened in words', async () => {
  const movement = {
    ...BALANCE,
    created_at: '2026-12-30T06:00:00Z',
    user_name: 'Ganesh Jadhav',
    reason: 'Used in production',
    reference_id: null,
    other_warehouse_code: null,
    balance_after: '80',
  };
  const requests = api(PLANNER, {
    'GET /inventory/movements': page(
      { ...movement, movement_id: 3, movement_type: 'transfer_out', quantity: '-40', other_warehouse_code: 'WH-PROD' },
      { ...movement, movement_id: 2, movement_type: 'issue', quantity: '-24', reference_id: 'Job card 2041' },
      { ...movement, movement_id: 1, movement_type: 'receipt', quantity: '1200' },
    ),
  });
  openApp('/inventory/movements?type=issue&from=2026-12-30');
  expect(await screen.findByText('Transferred to WH-PROD')).toBeInTheDocument();
  expect(screen.getByText('Used in production, Job card 2041')).toBeInTheDocument();
  expect(screen.getByText('-24 pcs')).toBeInTheDocument();
  expect(screen.getByText('+1,200 pcs')).toBeInTheDocument();
  const { params } = sent(requests, 'GET /inventory/movements').at(-1);
  expect(params.movement_type).toBe('issue');
  expect(new Date(params.created_from).getHours()).toBe(0);
});
