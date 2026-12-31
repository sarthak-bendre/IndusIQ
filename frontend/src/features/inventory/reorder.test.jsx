import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { daysFromNow } from '../../lib/format.js';
import { fakeApi, openApp, page, session } from '../../test/fakeApi.js';
import { describeRequest, explainPoint } from './reorderRules.js';

const person = (role, permissions) => ({
  user_id: 9,
  name: 'Divya Deshmukh',
  email: 'divya@example.com',
  role_name: role,
  permissions,
});
const OFFICER = person('Procurement Officer', [
  'stock.view',
  'requisition.create',
  'supplier.view',
  'supplier.view_prices',
]);
const PLANNER = person('Production Planner', ['stock.view', 'requisition.create']);
const STORE = person('Store/Warehouse Executive', ['stock.view']);

// The example from the roadmap: 20 a day, 5 days of delivery time and a safety stock of 30.
const BEARING = {
  material_id: 5,
  material_code: 'BRG-6004',
  material_name: 'Ball bearing 6004',
  unit: 'pcs',
  on_hand_quantity: '100',
  incoming_quantity: '50',
  needed_quantity: '20',
  projected_quantity: '130',
  used_quantity: '1800',
  days_counted: 90,
  daily_use: '20',
  lead_time_days: 5,
  safety_stock: '30',
  reorder_point: '130',
  is_manual: false,
  order_days: 30,
  target_quantity: '730',
  is_due: true,
  days_left: 6,
  requested_quantity: '0',
  suggested_quantity: '600',
  supplier_id: 4,
  supplier_name: 'Sahyadri Bearings',
  min_order_quantity: '100',
  pack_size: '50',
  unit_price: '112.5',
  value: '67500.00',
};
const GREASE = {
  ...BEARING,
  material_id: 6,
  material_code: 'LUB-GRS-EP2',
  material_name: 'Lithium grease EP2',
  unit: 'kg',
  requested_quantity: '40',
  suggested_quantity: '0',
};
const SHAFT = {
  ...BEARING,
  material_id: 7,
  material_code: 'SHF-SS-25',
  material_name: 'Shaft 25 mm',
  lead_time_days: 12,
  suggested_quantity: '40',
};
const MATERIAL = {
  material_id: 5,
  material_code: 'BRG-6004',
  material_name: 'Ball bearing 6004',
  category: 'Bearings',
  unit: 'pcs',
  standard_cost: null,
  safety_stock: '30',
  reorder_level: null,
  is_active: true,
};

const api = (user, items, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    'GET /analytics/reorder': page(...items),
    'GET /materials/5': [200, MATERIAL],
    'GET /analytics/reorder/5': [200, BEARING],
    'GET /inventory': page(),
    ...changes,
  });
const user = userEvent.setup();
const click = async (name) => user.click(await screen.findByRole('button', { name }));

afterEach(() => {
  cleanup();
  endSession();
});

test('the list explains the reorder point and the suggestion', async () => {
  api(OFFICER, [BEARING, GREASE]);
  openApp('/inventory/reorder');
  const row = within((await screen.findByText('BRG-6004')).closest('tr'));
  expect(row.getAllByText('130 pcs')).toHaveLength(2);
  expect(row.getByText('100 pcs in stock')).toBeInTheDocument();
  expect(row.getByText('50 pcs to come')).toBeInTheDocument();
  expect(row.getByText('20 pcs needed by plans')).toBeInTheDocument();
  expect(row.getByText('6 days')).toBeInTheDocument();
  expect(row.getByText('20 a day × 5 days + 30 safety stock')).toBeInTheDocument();
  expect(row.getByText('600 pcs')).toBeInTheDocument();
  expect(row.getByText('At least 100 pcs, in packs of 50 pcs')).toBeInTheDocument();
  expect(row.getByText('₹112.50 per piece')).toBeInTheDocument();

  const requested = within(screen.getByText('LUB-GRS-EP2').closest('tr'));
  expect(requested.getByText('Nothing more')).toBeInTheDocument();
  expect(requested.getByText('40 kg already requested')).toBeInTheDocument();
  expect(requested.queryByRole('button')).not.toBeInTheDocument();
  // One suggestion is no "all".
  expect(screen.queryByRole('button', { name: /^Request all/ })).not.toBeInTheDocument();
});

test('one click fills in a requisition, with the supplier and the price', async () => {
  const requests = api(OFFICER, [BEARING], { 'POST /procurement/requisitions': [201, { requisition_id: 31 }] });
  openApp('/inventory/reorder');
  await click('Request 600 pcs of BRG-6004');
  await screen.findByRole('heading', { level: 1, name: 'New requisition' });
  expect(screen.getByDisplayValue('Reorder point reached: BRG-6004')).toBeInTheDocument();
  expect(screen.getByDisplayValue(daysFromNow(5))).toBeInTheDocument();
  await click('Save draft');
  await waitFor(() =>
    expect(requests.find(({ name }) => name === 'POST /procurement/requisitions')?.body).toEqual({
      justification: 'Reorder point reached: BRG-6004',
      needed_by: daysFromNow(5),
      items: [{ material_id: 5, quantity: '600', preferred_supplier_id: 4, estimated_unit_price: '112.5' }],
    }),
  );
});

test('all suggestions fit into one requisition, and it waits for the slowest delivery', async () => {
  api(OFFICER, [BEARING, GREASE, SHAFT]);
  openApp('/inventory/reorder');
  await click('Request all 2');
  await screen.findByRole('heading', { level: 1, name: 'New requisition' });
  expect(screen.getByDisplayValue('Reorder point reached: BRG-6004, SHF-SS-25')).toBeInTheDocument();
  expect(screen.getByDisplayValue(daysFromNow(12))).toBeInTheDocument();
  expect(screen.getByDisplayValue('600')).toBeInTheDocument();
  expect(screen.getByDisplayValue('40')).toBeInTheDocument();
});

test('a planner sees no prices, and a store keeper cannot request', async () => {
  const withoutPrice = { ...BEARING, unit_price: null, value: null };
  const requests = api(PLANNER, [withoutPrice], { 'POST /procurement/requisitions': [201, { requisition_id: 31 }] });
  openApp('/inventory/reorder');
  await click('Request 600 pcs of BRG-6004');
  expect(screen.queryByText(/₹/)).not.toBeInTheDocument();
  await click('Save draft');
  await waitFor(() =>
    expect(requests.find(({ name }) => name === 'POST /procurement/requisitions')?.body.items).toEqual([
      expect.objectContaining({ material_id: 5, quantity: '600', preferred_supplier_id: null }),
    ]),
  );
  cleanup();
  endSession();

  api(STORE, [withoutPrice]);
  openApp('/inventory/reorder');
  await screen.findByText('BRG-6004');
  expect(screen.queryByRole('button', { name: /^Request/ })).not.toBeInTheDocument();
});

test('the page of a material shows the calculation, also when there is enough', async () => {
  api(OFFICER, []);
  openApp('/materials/5');
  expect(await screen.findByText('20 pcs a day: 1,800 pcs in 90 days')).toBeInTheDocument();
  expect(screen.getByText('Time to reorder')).toBeInTheDocument();
  expect(screen.getByText('5 days from Sahyadri Bearings')).toBeInTheDocument();
  expect(screen.getByText('130 pcs: 20 a day × 5 days + 30 safety stock')).toBeInTheDocument();
  expect(
    screen.getByText('130 pcs: 100 pcs in stock, 50 pcs to come, 20 pcs needed by plans'),
  ).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Request 600 pcs' })).toBeInTheDocument();
  cleanup();
  endSession();

  const enough = { ...BEARING, projected_quantity: '900', is_due: false, days_left: 45, suggested_quantity: '0' };
  api(OFFICER, [], { 'GET /analytics/reorder/5': [200, enough] });
  openApp('/materials/5');
  expect(await screen.findByText('Enough for now')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Request/ })).not.toBeInTheDocument();
});

test('a point without a calculation says why', () => {
  expect(explainPoint({ ...BEARING, is_manual: true })).toBe('Typed in on the material');
  expect(explainPoint({ ...BEARING, used_quantity: '0' })).toBe('30 safety stock, because nothing was used lately');
  expect(explainPoint({ ...BEARING, lead_time_days: null })).toBe('30 safety stock, because no supplier sells it');
});

test('a long list of materials still fits into the reason', () => {
  const many = Array.from({ length: 100 }, (_, index) => ({ ...BEARING, material_code: `BRG-${6000 + index}` }));
  const { justification, items } = describeRequest(many);
  expect(items).toHaveLength(100);
  expect(justification).toMatch(/BRG-6009 and 90 more$/);
});
