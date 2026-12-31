import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { today } from '../../lib/format.js';
import { ADMIN, error, fakeApi, openApp, page, session, SETTINGS } from '../../test/fakeApi.js';

const person = (role, permissions) => ({
  user_id: 9,
  name: 'Sunita Pawar',
  email: 'sunita@example.com',
  role_name: role,
  permissions,
});
const FINANCE = person('Finance Manager', [
  'spend.view',
  'supplier.view',
  'supplier.view_prices',
  'supplier.view_scores',
  'purchase_order.view',
  'material.view',
  'stock.view',
]);
const VIEWER = person('Management Viewer', ['spend.view', 'supplier.view_scores']);
const OFFICER = person('Procurement Officer', ['supplier.view_scores', 'supplier.view_prices', 'supplier.view']);
const STORE = person('Store/Warehouse Executive', ['stock.view', 'material.view']);

const DATES = { from_date: '2026-07-01', to_date: '2026-12-30' };
const NOTHING = {
  ...DATES,
  month_from: '2026-12-01',
  to_approve: null,
  to_inspect: null,
  shortages: null,
  to_reorder: null,
  late_orders: null,
  open_orders: null,
  stock_value: null,
  excess_value: null,
  month_spend: null,
  spend_by_month: null,
  orders_due: null,
  orders_on_time: null,
  on_time_percent: null,
};
const MONEY = {
  stock_value: '1677490.70',
  excess_value: '148000.00',
  month_spend: '86400.00',
  spend_by_month: [
    { month: '2026-11-01', amount: '352000.00' },
    { month: '2026-12-01', amount: '86400.00' },
  ],
  orders_due: 36,
  orders_on_time: 26,
  on_time_percent: '72.2',
};
const WEIGHTS = { delivery: '35', quality: '30', cost: '20', reliability: '15' };
const SAHYADRI = {
  supplier_id: 4,
  supplier_name: 'Sahyadri Bearings',
  supplier_is_active: true,
  score: '88.0',
  delivery: '75',
  quality: '95',
  cost: '96.25',
  reliability: '93.3',
  orders_due: 4,
  orders_on_time: 3,
  lines_inspected: 9,
};
const NEW_SUPPLIER = {
  ...SAHYADRI,
  supplier_id: 5,
  supplier_name: 'Godavari Paints',
  score: null,
  delivery: null,
  orders_due: 0,
  orders_on_time: 0,
};
const SCORES = { ...DATES, weights: WEIGHTS, orders_needed: 3, suppliers: [SAHYADRI, NEW_SUPPLIER] };
const LINE = {
  receipt_item_id: 1,
  receipt_id: 31,
  receipt_number: 'GR-0031',
  received_on: '2026-12-04',
  po_id: 8,
  po_number: 'PO-0008',
  supplier_id: 4,
  supplier_name: 'Sahyadri Bearings',
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  category: 'Bearings',
  unit: 'pcs',
  accepted_percent: '95',
  accepted_quantity: '95',
  rejected_quantity: '5',
  reason: 'Rust on the outer ring',
  unit_price: '186',
  price_variance: '522.50',
  spend: '17670.00',
};
const SPENDING = {
  ...DATES,
  spend: '438400.00',
  order_count: 12,
  price_variance: '-1250.00',
  by_month: MONEY.spend_by_month,
  by_supplier: [
    { supplier_id: 4, name: 'Sahyadri Bearings', amount: '400000.00' },
    { supplier_id: 5, name: 'Godavari Paints', amount: '38400.00' },
  ],
  by_category: Array.from({ length: 11 }, (_, index) => ({ name: `Category ${index}`, amount: `${1100 - index}` })),
};
const GEARBOX = {
  material_id: 21,
  material_code: 'SPR-GBX-01',
  material_name: 'Gearbox for the yard crane',
  unit: 'pcs',
  category: 'Spare parts',
  on_hand_quantity: '1',
  oldest_on: '2026-03-05',
  last_used_on: null,
  used_quantity: '0',
  days_counted: 90,
  is_slow: true,
  kept_quantity: '1',
  excess_quantity: '0',
  stock_value: '68000.00',
  excess_value: '0.00',
};
const STUDS = {
  ...GEARBOX,
  material_id: 22,
  material_code: 'FST-M16-90',
  material_name: 'Stud M16 x 90',
  category: 'Fasteners',
  on_hand_quantity: '5000',
  oldest_on: '2026-10-20',
  last_used_on: '2026-12-22',
  is_slow: false,
  kept_quantity: '1000',
  excess_quantity: '4000',
  stock_value: '120000.00',
  excess_value: '96000.00',
};
const IDLE = {
  ...page(GEARBOX, STUDS)[1],
  slow_count: 1,
  excess_count: 1,
  slow_days: 90,
  excess_days: 180,
  slow_value: '68000.00',
  excess_value: '96000.00',
  by_age: [
    { from_days: 0, to_days: 30, value: '310000.00' },
    { from_days: 31, to_days: 90, value: '120000.00' },
    { from_days: 91, to_days: 180, value: '9000.00' },
    { from_days: 181, to_days: null, value: '68000.00' },
  ],
};
const SEAL = {
  po_item_id: 71,
  po_id: 44,
  number: 'PO-0044',
  sent_at: '2026-12-18T06:00:00Z',
  supplier_id: 9,
  supplier_name: 'Shivneri Seals',
  material_id: 14,
  material_code: 'SEA-MEC-40',
  material_name: 'Mechanical seal 40 mm',
  unit: 'pcs',
  quantity: '30',
  unit_price: '2450',
  increase_percent: '22.5',
  extra_cost: '13500.00',
  last_order: {
    po_id: 39,
    number: 'PO-0039',
    supplier_name: 'Koyna Seals',
    sent_at: '2026-11-02T06:00:00Z',
    unit_price: '2000',
  },
};
const INCREASES = { ...page(SEAL)[1], limit_percent: '10', extra_cost: '13500.00' };

const api = (user, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    'GET /analytics/dashboard': [200, NOTHING],
    'GET /analytics/procurement': [200, SPENDING],
    'GET /analytics/procurement/purchases': page(LINE),
    'GET /analytics/suppliers': [200, SCORES],
    'GET /analytics/excess-stock': [200, IDLE],
    'GET /analytics/price-increases': [200, INCREASES],
    'GET /suppliers/4/performance': [200, { ...DATES, ...SAHYADRI, weights: WEIGHTS, orders_needed: 3 }],
    'GET /suppliers/4/performance/orders': page(),
    'GET /suppliers/4/performance/goods': page(LINE),
    ...changes,
  });
const sent = (requests, name) => requests.filter((request) => request.name === name);

const user = userEvent.setup();
const click = async (name) => user.click(await screen.findByRole('button', { name }));
const heading = (name) => screen.findByRole('heading', { level: 1, name });

afterEach(() => {
  cleanup();
  endSession();
});

// The dashboard

test('each card shows a number and leads to the list it was counted from', async () => {
  const work = { to_approve: 2, to_inspect: 0, shortages: 4, to_reorder: 7, late_orders: 1, open_orders: 5 };
  api(FINANCE, { 'GET /analytics/dashboard': [200, { ...NOTHING, ...MONEY, ...work }] });
  openApp('/');
  const links = {
    'Waiting for your approval': [2, '/procurement/approvals'],
    'Deliveries to inspect': [0, '/procurement/deliveries?status=pending_inspection'],
    'Material shortages': [4, '/production/shortages'],
    'Late orders': [1, '/procurement/orders?late=true'],
    'Materials to reorder': [7, '/inventory/reorder'],
    'Open orders': [5, '/procurement/orders?status=open'],
    'Stock value': ['₹16,77,491', '/analytics/stock'],
    'Excess stock': ['₹1,48,000', '/analytics/idle-stock?show=excess'],
    'Spent this month': ['₹86,400', '/analytics/spending?from=2026-12-01&to=2026-12-30'],
    'Orders delivered on time': ['72.2%', '/analytics/suppliers?from=2026-07-01&to=2026-12-30'],
  };
  await screen.findByRole('list', { name: 'What needs attention' });
  for (const [label, [value, target]] of Object.entries(links)) {
    const card = screen.getByRole('link', { name: new RegExp(`^${label}`) });
    expect(card).toHaveAttribute('href', target);
    expect(within(card).getByText(String(value))).toBeInTheDocument();
  }
  expect(screen.getByText('26 of 36 orders due since 1 Jul 2026')).toBeInTheDocument();
  await user.click(await screen.findByText('Show the numbers'));
  expect(within(screen.getByRole('region', { name: 'Spending by month' })).getByText('₹3,52,000.00')).toBeVisible();
});

test('a store keeper gets only the work, and no report about money', async () => {
  const requests = api(STORE, {
    'GET /analytics/dashboard': [200, { ...NOTHING, to_inspect: 1, to_reorder: 7 }],
  });
  openApp('/');
  const work = await screen.findByRole('list', { name: 'What needs attention' });
  expect(within(work).getAllByRole('link')).toHaveLength(2);
  expect(screen.queryByRole('list', { name: 'Money and suppliers' })).not.toBeInTheDocument();
  expect(screen.queryByText('Spending by month')).not.toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: 'Reports' }));
  await heading('Slow and excess stock');
  // One report needs no tabs.
  expect(screen.queryByRole('navigation', { name: 'Reports' })).not.toBeInTheDocument();
  cleanup();

  openApp('/analytics/spending');
  await heading('Your role cannot open this page');
  expect(sent(requests, 'GET /analytics/procurement')).toHaveLength(0);
});

test('someone without figures is told so, and a failure too', async () => {
  api(ADMIN);
  openApp('/');
  expect(await screen.findByText(/^There are no figures for the role Administrator/)).toBeInTheDocument();
  cleanup();
  endSession();

  api(ADMIN, { 'GET /analytics/dashboard': error(500, 'internal', 'Something went wrong.') });
  openApp('/');
  expect(await screen.findByText('Something went wrong.')).toBeInTheDocument();
});

// Reports

test('the officer sees price increases and supplier scores', async () => {
  api(OFFICER);
  openApp('/analytics');
  await heading('Price increases');
  expect(screen.getByRole('link', { name: 'Supplier scores' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Spending' })).not.toBeInTheDocument();
});

test('the dates apply to the figures, the list, the links and the other reports', async () => {
  const requests = api(FINANCE);
  openApp('/analytics/spending?from=2026-10-01&to=2026-12-15');
  await screen.findByText('₹4,38,400');
  expect(screen.getByText('Paid below standard cost')).toBeInTheDocument();
  expect(screen.getByLabelText('Period')).toHaveDisplayValue('Own dates');
  const dates = { from: '2026-10-01', to: '2026-12-15' };
  expect(sent(requests, 'GET /analytics/procurement')[0].params).toEqual(dates);
  const bought = within(await screen.findByRole('region', { name: 'What was bought' }));
  expect(bought.getByText('₹186.00 per piece')).toBeInTheDocument();
  expect(bought.getByText('₹522.50 above standard cost')).toBeInTheDocument();
  expect(bought.getByText('5 pcs rejected: Rust on the outer ring')).toBeInTheDocument();
  expect(sent(requests, 'GET /analytics/procurement/purchases')[0].params).toMatchObject(dates);
  expect(screen.getByRole('link', { name: 'Stock value' })).toHaveAttribute(
    'href',
    '/analytics/stock?from=2026-10-01&to=2026-12-15',
  );
  expect(screen.getByRole('link', { name: 'Godavari Paints' })).toHaveAttribute(
    'href',
    '/analytics/suppliers/5?from=2026-10-01&to=2026-12-15',
  );

  await user.selectOptions(screen.getByLabelText('Period'), 'This month');
  const firstOfMonth = `${today().slice(0, 8)}01`;
  await waitFor(() =>
    expect(sent(requests, 'GET /analytics/procurement').at(-1).params).toEqual({ from: firstOfMonth, to: today() }),
  );
});

test('a long list of amounts ends with the rest in one row', async () => {
  api(FINANCE);
  openApp('/analytics/spending');
  const categories = await screen.findByRole('region', { name: 'By category' });
  expect(within(categories).getAllByRole('listitem')).toHaveLength(9);
  expect(within(categories).getByText('3 others').closest('li')).toHaveTextContent('₹3,273');
  expect(within(screen.getByRole('region', { name: 'By supplier' })).getAllByRole('listitem')).toHaveLength(2);
});

test('dates that the API refuses are explained beside the field', async () => {
  const refusal = error(422, 'invalid', 'Check the dates.', { from: 'Choose at most three years.' });
  api(FINANCE, { 'GET /analytics/procurement': refusal });
  openApp('/analytics/spending?from=2010-01-01&to=2026-12-15');
  expect(await screen.findByText('Choose at most three years.')).toBeInTheDocument();
});

test('the file for Excel has the name and the filters of the list', async () => {
  const saved = [];
  URL.createObjectURL = (blob) => saved.push(blob) && 'blob:file';
  URL.revokeObjectURL = () => {};
  const names = [];
  const press = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function save() {
    names.push(this.download);
  });
  const file = [200, 'the file', { 'content-disposition': 'attachment; filename="spending.csv"' }];
  const requests = api(FINANCE, { 'GET /analytics/procurement/export': file });
  openApp('/analytics/spending?from=2026-10-01&to=2026-12-15&category=Bearings');
  await click('Download for Excel');
  await waitFor(() => expect(names).toEqual(['spending.csv']));
  expect(saved).toEqual(['the file']);
  expect(sent(requests, 'GET /analytics/procurement/export')[0].params).toEqual({
    from: '2026-10-01',
    to: '2026-12-15',
    category: 'Bearings',
  });
  press.mockRestore();
});

test('a viewer sees values, but no prices and no links to pages they cannot open', async () => {
  const hidden = { accepted_quantity: null, rejected_quantity: null, unit_price: null, price_variance: null };
  api(VIEWER, { 'GET /analytics/procurement/purchases': page({ ...LINE, ...hidden }) });
  openApp('/analytics/spending');
  const table = within(await screen.findByRole('region', { name: 'What was bought' }));
  expect(table.getByText('95%')).toBeInTheDocument();
  expect(table.getByText('₹17,670.00')).toBeInTheDocument();
  expect(table.getByText('Rejected: Rust on the outer ring')).toBeInTheDocument();
  expect(table.queryByText(/standard cost/i)).not.toBeInTheDocument();
  expect(table.queryByRole('columnheader', { name: 'Price' })).not.toBeInTheDocument();
  expect(table.queryByRole('link')).not.toBeInTheDocument();
});

// Supplier scores

test('a supplier with too few orders gets no score', async () => {
  api(VIEWER);
  openApp('/analytics/suppliers');
  const row = (name) => within(screen.getByRole('link', { name }).closest('tr'));
  await screen.findByRole('region', { name: 'Supplier scores' });
  expect(row('Sahyadri Bearings').getByText('88')).toBeInTheDocument();
  expect(row('Sahyadri Bearings').getByText('3 of 4')).toBeInTheDocument();
  expect(row('Godavari Paints').getByText('Too few orders')).toBeInTheDocument();
  expect(row('Godavari Paints').getByText('No data')).toBeInTheDocument();
  expect(screen.getByText('3 of 4 orders that were due arrived on time.')).toBeInTheDocument();
  expect(screen.getByText(/35% delivery, 30% quality, 20% cost and 15% reliability/)).toBeInTheDocument();
});

test('the scorecard shows what each part adds, and passes a missing part on to the others', async () => {
  api(FINANCE);
  openApp('/analytics/suppliers/4');
  await heading('Sahyadri Bearings');
  const rows = () => screen.getByRole('region', { name: 'Parts of the score' }).querySelectorAll('tbody tr');
  const cells = () => [...rows()].map((row) => [...row.cells].slice(1).map((cell) => cell.textContent));
  await screen.findByRole('region', { name: 'Parts of the score' });
  // 26.25 + 28.5 + 19.25 + 14 = 88
  expect(cells()).toEqual([
    ['75', '35%', '26.25'],
    ['95', '30%', '28.5'],
    ['96.25', '20%', '19.25'],
    ['93.3', '15%', '14'],
  ]);
  cleanup();
  endSession();

  const partial = { ...DATES, ...SAHYADRI, quality: null, cost: null, weights: WEIGHTS, orders_needed: 3 };
  api(FINANCE, { 'GET /suppliers/4/performance': [200, partial] });
  openApp('/analytics/suppliers/4');
  await screen.findByRole('region', { name: 'Parts of the score' });
  expect(cells()).toEqual([
    ['75', '70%', '52.5'],
    ['No data', '0%', '0'],
    ['No data', '0%', '0'],
    ['93.3', '30%', '27.99'],
  ]);
});

test('weights must add up to 100', async () => {
  const requests = api(ADMIN, { 'GET /settings': [200, SETTINGS], 'PUT /settings': [200, SETTINGS] });
  openApp('/admin/settings');
  const quality = await screen.findByLabelText('Quality');
  await user.clear(quality);
  await user.type(quality, '40.5');
  await click('Save changes');
  expect(await screen.findByText('Together the four must be 100. They are now 110.5.')).toBeInTheDocument();
  expect(sent(requests, 'PUT /settings')).toHaveLength(0);

  const delivery = screen.getByLabelText('Delivery');
  await user.clear(delivery);
  await user.type(delivery, '24.5');
  await click('Save changes');
  await waitFor(() =>
    expect(sent(requests, 'PUT /settings')[0]?.body).toMatchObject({
      score_weight_delivery: '24.5',
      score_weight_quality: '40.5',
    }),
  );
});

// Slow and excess stock, and price increases

const rowOf = (text) => within(screen.getByText(text).closest('tr'));

test('a spare part can be slow without being in excess', async () => {
  const requests = api(FINANCE);
  openApp('/analytics/idle-stock');
  await screen.findByText('SPR-GBX-01');
  expect(rowOf('SPR-GBX-01').getByText('Never')).toBeInTheDocument();
  expect(rowOf('SPR-GBX-01').getByText('Slow')).toBeInTheDocument();
  expect(rowOf('SPR-GBX-01').getByText('None')).toBeInTheDocument();
  expect(rowOf('FST-M16-90').getByText('4,000 pcs')).toBeInTheDocument();
  expect(rowOf('FST-M16-90').getByText('₹96,000')).toBeInTheDocument();
  expect(rowOf('FST-M16-90').queryByText('Slow')).not.toBeInTheDocument();
  expect(screen.getByText(/^1 material, in stock for 90 days without any use/)).toBeInTheDocument();
  const ages = within(screen.getByRole('region', { name: 'All stock by age' }));
  expect(ages.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Up to 30 days₹3,10,000',
    '31 to 90 days₹1,20,000',
    '91 to 180 days₹9,000',
    'More than 180 days₹68,000',
  ]);
  await user.selectOptions(screen.getByLabelText('Show'), 'Excess only');
  await waitFor(() =>
    expect(sent(requests, 'GET /analytics/excess-stock').at(-1).params).toEqual({ show: 'excess' }),
  );
});

test('a store keeper sees how much is idle, but not what it is worth', async () => {
  const hidden = { stock_value: null, excess_value: null };
  const items = [GEARBOX, STUDS].map((item) => ({ ...item, ...hidden }));
  const idle = { ...IDLE, items, slow_value: null, excess_value: null, by_age: null };
  api(STORE, { 'GET /analytics/excess-stock': [200, idle] });
  openApp('/analytics/idle-stock');
  expect(await screen.findByText('4,000 pcs')).toBeInTheDocument();
  expect(screen.getAllByText('1 material')).toHaveLength(2);
  expect(screen.queryByText(/₹/)).not.toBeInTheDocument();
  expect(screen.queryByText('All stock by age')).not.toBeInTheDocument();
});

test('a price increase names both orders, the percentage and the extra cost', async () => {
  const approver = person('Finance Manager', [...FINANCE.permissions, 'requisition.approve_high_value']);
  const requests = api(approver);
  openApp('/analytics/prices?from=2026-10-01&to=2026-12-31');
  await screen.findByText('22.5%');
  const row = rowOf('22.5%');
  expect(row.getByText('₹2,450.00')).toBeInTheDocument();
  expect(row.getByText('₹2,000.00 before')).toBeInTheDocument();
  expect(row.getByText('₹13,500.00')).toBeInTheDocument();
  expect(row.getByRole('link', { name: 'PO-0044' })).toHaveAttribute('href', '/procurement/orders/44');
  expect(row.getByRole('link', { name: 'PO-0039' })).toHaveAttribute('href', '/procurement/orders/39');
  expect(row.getByText('Koyna Seals')).toBeInTheDocument();
  expect(screen.getByText(/rose by 10% or more/)).toBeInTheDocument();
  expect(sent(requests, 'GET /analytics/price-increases')[0].params).toMatchObject({
    from: '2026-10-01',
    to: '2026-12-31',
  });
});

test('the administrator changes the limits, within reason', async () => {
  const requests = api(ADMIN, { 'GET /settings': [200, SETTINGS], 'PUT /settings': [200, SETTINGS] });
  openApp('/admin/settings');
  const slow = await screen.findByLabelText('Stock is slow after, in days');
  expect(slow).toHaveDisplayValue('90');
  await user.clear(slow);
  await user.type(slow, '3');
  await click('Save changes');
  expect(await screen.findByText('Enter 7 to 1095 days')).toBeInTheDocument();
  expect(sent(requests, 'PUT /settings')).toHaveLength(0);
  await user.clear(slow);
  await user.type(slow, '120');
  await click('Save changes');
  await waitFor(() =>
    expect(sent(requests, 'PUT /settings')[0]?.body).toEqual({ ...SETTINGS, slow_days: 120 }),
  );
});
