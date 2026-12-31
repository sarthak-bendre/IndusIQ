import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { daysFromNow } from '../../lib/format.js';
import { fakeApi, openApp, page, session, VIEWER } from '../../test/fakeApi.js';

const person = (name, role, permissions) => ({
  user_id: 9,
  name,
  email: 'someone@example.com',
  role_name: role,
  permissions,
});
const OFFICER = person('Divya Deshmukh', 'Procurement Officer', [
  'purchase_order.manage',
  'requisition.create',
  'shortage.view',
  'stock.view',
]);
const MANAGER = person('Rohan Kulkarni', 'Procurement Manager', ['requisition.approve', 'supplier.view_prices']);
const STORE = person('Vikram Shinde', 'Store/Warehouse Executive', ['stock.view', 'stock.move']);

const alert = (id, kind, isNew, details) => ({
  alert_id: id,
  kind,
  raised_at: '2026-12-31T04:00:00Z',
  is_new: isNew,
  details,
});
const SHORTAGE = alert(12, 'shortage', true, {
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  unit: 'pcs',
  shortage: '55',
  short_from: '2027-01-12',
  plans: [
    { plan_id: 1, number: 'PP-0001' },
    { plan_id: 2, number: 'PP-0002' },
  ],
});
const LATE = alert(11, 'late_order', false, {
  po_id: 8,
  number: 'PO-0008',
  supplier_name: 'Sahyadri Bearings',
  expected_date: daysFromNow(-6),
});
const REORDER = alert(10, 'reorder', false, {
  material_id: 5,
  material_code: 'BRG-6004',
  material_name: 'Ball bearing 6004',
  unit: 'pcs',
  projected: '130',
  reorder_point: '130',
  suggested: '600',
});
const APPROVAL = alert(9, 'approval', false, {
  requisition_id: 7,
  number: 'PR-0007',
  justification: 'Seals for the January pumps',
  total_value: '73500.00',
  requested_by_name: 'Divya Deshmukh',
  submitted_at: '2026-12-30T08:00:00Z',
});
const PRICE = alert(8, 'price_increase', false, {
  material_id: 14,
  material_code: 'SEA-MEC-40',
  material_name: 'Mechanical seal 40 mm',
  unit: 'pcs',
  po_id: 44,
  number: 'PO-0044',
  supplier_name: 'Shivneri Seals',
  unit_price: '2450',
  last_price: '2000',
  increase_percent: '22.5',
});

const api = (user, alerts, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    'GET /alerts': page(...alerts),
    'GET /alerts/count': [200, { total: alerts.length, new: alerts.filter((one) => one.is_new).length }],
    'POST /alerts/seen': [204, null],
    ...changes,
  });
const sent = (requests, name) => requests.filter((request) => request.name === name);
const user = userEvent.setup();

afterEach(() => {
  cleanup();
  endSession();
});

test('each alert says what is wrong and leads to where it can be solved', async () => {
  api(OFFICER, [SHORTAGE, LATE, REORDER]);
  openApp('/alerts');
  const links = {
    'BRG-6205 is 55 pcs short': '/production/shortages',
    'PO-0008 is 6 days late': '/procurement/orders/8',
    'Time to order 600 pcs of BRG-6004': '/materials/5',
  };
  await screen.findByRole('region', { name: 'Alerts' });
  for (const [name, target] of Object.entries(links)) {
    expect(screen.getByRole('link', { name })).toHaveAttribute('href', target);
  }
  expect(screen.getByText('Ball bearing 6205. From 12 Jan 2027, needed by PP-0001, PP-0002')).toBeInTheDocument();
  expect(screen.getByText(/^Ball bearing 6004. The projected stock is 130 pcs/)).toBeInTheDocument();
});

test('approvers see what waits for them and what became more expensive', async () => {
  api(MANAGER, [APPROVAL, PRICE]);
  openApp('/alerts');
  expect(await screen.findByRole('link', { name: 'PR-0007 waits for your decision' })).toHaveAttribute(
    'href',
    '/procurement/requisitions/7',
  );
  expect(screen.getByRole('link', { name: 'SEA-MEC-40 costs 22.5% more' })).toBeInTheDocument();
  expect(
    screen.getByText('₹2,450.00 instead of ₹2,000.00, on PO-0044 from Shivneri Seals'),
  ).toBeInTheDocument();
  // Only the kinds that this role gets.
  const kinds = within(screen.getByLabelText('Kind')).getAllByRole('option');
  expect(kinds.map((option) => option.textContent)).toEqual(['All', 'Late order', 'Approval', 'Price increase']);
});

test('the menu counts the new ones until they were on the page, where they stay marked', async () => {
  let unseen = 1;
  const requests = api(OFFICER, [SHORTAGE, LATE], {
    'GET /alerts/count': () => [200, { total: 2, new: unseen }],
    'POST /alerts/seen': () => {
      unseen = 0;
      return [204, null];
    },
  });
  openApp('/account');
  await user.click(await screen.findByRole('link', { name: 'Alerts 1 new' }));
  await waitFor(() => expect(sent(requests, 'POST /alerts/seen').map(({ body }) => body)).toEqual([{ alert_id: 12 }]));
  expect(await screen.findByRole('link', { name: 'Alerts' })).toBeInTheDocument();
  expect(screen.getAllByText('New to you')).toHaveLength(1);
  expect(sent(requests, 'GET /alerts')).toHaveLength(1);
});

test('a filtered list does not mark the others as seen', async () => {
  const requests = api(OFFICER, [SHORTAGE]);
  openApp('/alerts?kind=shortage');
  await screen.findByText('New to you');
  expect(sent(requests, 'GET /alerts')[0].params).toEqual({ kind: 'shortage' });
  expect(sent(requests, 'POST /alerts/seen')).toHaveLength(0);
});

test('with nothing to do, the page says so', async () => {
  const requests = api(OFFICER, []);
  openApp('/alerts');
  expect(await screen.findByText('Nothing needs your attention.')).toBeInTheDocument();
  expect(sent(requests, 'POST /alerts/seen')).toHaveLength(0);
});

test('roles that cannot act on any alert get no menu entry and ask for no count', async () => {
  for (const reader of [STORE, VIEWER]) {
    const requests = api(reader, []);
    openApp('/alerts');
    await screen.findByRole('heading', { level: 1, name: 'Your role cannot open this page' });
    expect(screen.queryByRole('link', { name: /^Alerts/ })).not.toBeInTheDocument();
    expect(requests.filter(({ name }) => name.includes('/alerts'))).toHaveLength(0);
    cleanup();
    endSession();
  }
});
