import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { today } from '../../lib/format.js';
import { error, fakeApi, openApp, session } from '../../test/fakeApi.js';

const person = (name, role, permissions) => ({
  user_id: 9,
  name,
  email: 'someone@example.com',
  role_name: role,
  permissions,
});
const PLANNER = person('Asha Patil', 'Production Planner', [
  'stock.view',
  'production.manage',
  'shortage.view',
  'requisition.create',
]);
const MANAGER = person('Rohan Kulkarni', 'Procurement Manager', ['stock.view', 'shortage.view']);
const STORE = person('Vikram Shinde', 'Store/Warehouse Executive', ['stock.view', 'stock.move']);

const BEARING = { material_id: 3, material_code: 'BRG-6205', material_name: 'Ball bearing 6205', unit: 'pcs' };
const GREASE = { material_id: 4, material_code: 'LUB-GRS-EP2', material_name: 'Bearing grease', unit: 'kg' };
const PRODUCT = {
  product_id: 6,
  product_code: 'KRS-MB-50',
  product_name: 'Krishna monoblock pump, 50 mm',
  is_active: true,
  created_at: '2026-12-01T10:00:00Z',
  current_bom_id: 12,
  current_bom_version: 2,
};
const names = { product_id: 6, product_code: PRODUCT.product_code, product_name: PRODUCT.product_name };
const DRAFT = {
  ...names,
  plan_id: 7,
  number: 'PP-0007',
  status: 'draft',
  planned_quantity: 100,
  start_date: '2037-01-20',
  due_date: '2037-02-03',
  is_late: false,
  short_materials: null,
  created_by_name: 'Asha Patil',
  created_at: '2026-12-30T10:00:00Z',
  version: 3,
  note: 'For Nashik',
  bom_id: null,
  bom_version: null,
  confirmed_at: null,
  started_at: null,
  ended_at: null,
  end_reason: null,
  materials: [],
  actions: ['edit', 'confirm', 'cancel'],
};
const material = (item, gross, reserved = {}, issued = '0') => ({
  ...item,
  gross_quantity: gross,
  issued_quantity: issued,
  reserved_quantity: String(Object.values(reserved).reduce((sum, each) => sum + Number(each), 0)),
  reservations: Object.entries(reserved).map(([code, quantity], index) => ({
    warehouse_id: index + 1,
    warehouse_code: code,
    quantity,
  })),
});
const CONFIRMED = {
  ...DRAFT,
  status: 'confirmed',
  short_materials: 1,
  bom_id: 12,
  bom_version: 2,
  confirmed_at: '2026-12-30T11:00:00Z',
  materials: [material(BEARING, '200', { 'WH-FAST': '80' }), material(GREASE, '5')],
  actions: ['reserve', 'release', 'cancel'],
};
const STARTED = {
  ...CONFIRMED,
  status: 'in_progress',
  short_materials: 0,
  started_at: '2037-01-20T03:00:00Z',
  materials: [
    material(BEARING, '200', { 'WH-FAST': '80', 'WH-PROD': '40' }, '80'),
    material(GREASE, '5', { 'WH-MAIN': '5' }),
  ],
  actions: ['cancel'],
};
const check = (changes) => ({
  needed_quantity: '5',
  on_hand_quantity: '60',
  reserved_for_others: '0',
  usable_quantity: '60',
  incoming_quantity: '0',
  incoming_orders: [],
  safety_stock: '20',
  shortage: '0',
  shortage_with_safety_stock: '0',
  wanted_by_others: '0',
  requested_quantity: '0',
  to_request_quantity: '0',
  ...changes,
});
const SHORT_BEARING = {
  needed_quantity: '200',
  usable_quantity: '120',
  safety_stock: '30',
  shortage: '80',
  shortage_with_safety_stock: '110',
  to_request_quantity: '110',
};
const requirements = (changes) => ({
  plan_id: 7,
  bom_id: 12,
  bom_version: 2,
  problem: null,
  items: [
    {
      ...BEARING,
      gross_quantity: '200',
      issued_quantity: '0',
      reserved_quantity: '80',
      stock: check({ ...SHORT_BEARING, ...changes }),
    },
    { ...GREASE, gross_quantity: '5', issued_quantity: '0', reserved_quantity: '0', stock: check() },
  ],
});
const SHORTAGE = {
  ...BEARING,
  ...check(SHORT_BEARING),
  short_from: '2037-01-20',
  plans: [
    { plan_id: 7, number: 'PP-0007', start_date: '2037-01-20', needed_quantity: '200' },
    { plan_id: 9, number: 'PP-0009', start_date: '2037-01-12', needed_quantity: '20' },
  ],
};
const BOM = {
  ...names,
  bom_id: 12,
  version: 2,
  status: 'draft',
  effective_from: '2037-01-15',
  effective_to: null,
  note: null,
  material_count: 2,
  created_by_name: 'Asha Patil',
  created_at: '2026-12-01T10:00:00Z',
  revision: 4,
  items: [
    { ...BEARING, material_is_active: true, quantity_per_unit: '2', scrap_percent: '0' },
    { ...GREASE, material_is_active: true, quantity_per_unit: '0.05', scrap_percent: '2.5' },
  ],
  actions: ['edit', 'activate'],
};

const PLANS = '/production/plans';
const BOMS = '/production/boms';
const page = (...items) => [200, { items, total: items.length, page: 1, page_size: 25 }];

const api = (user, plan, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    [`GET ${PLANS}`]: page(plan),
    [`GET ${PLANS}/7`]: [200, plan],
    [`GET ${PLANS}/7/requirements`]: [200, requirements()],
    'GET /production/shortages': page(SHORTAGE),
    'GET /products': page(PRODUCT),
    'GET /products/6': [200, PRODUCT],
    [`GET ${BOMS}`]: page(BOM),
    [`GET ${BOMS}/12`]: [200, BOM],
    'GET /materials': page({ ...BEARING, is_active: true }),
    ...changes,
  });
const sent = (requests, name) => requests.filter((request) => request.name === name);

const user = userEvent.setup();
const click = async (name) => user.click(await screen.findByRole('button', { name }));
const replaceText = async (label, text) => {
  await user.clear(screen.getByLabelText(label));
  if (text) await user.type(screen.getByLabelText(label), text);
};
const inDialog = async () => within(await screen.findByRole('dialog'));
const heading = (name) => screen.findByRole('heading', { name });
/** The cells of the row of this material, as text. */
const row = async (code) =>
  within((await screen.findByRole('link', { name: code })).closest('tr'))
    .getAllByRole('cell')
    .map((cell) => cell.textContent);

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
  endSession();
});

// The gate: 100 pumps need 200 bearings; with 120 usable, shortage is 80

test('a plan shows the shortage before and with safety stock', async () => {
  api(PLANNER, CONFIRMED);
  openApp(`${PLANS}/7`);
  const [, needed, reserved, usable, incoming, shortage, withSafety] = await row('BRG-6205');
  expect(needed).toBe('200 pcs');
  expect(reserved).toBe('80 pcs in WH-FAST');
  expect(usable).toBe('120 pcs');
  expect(incoming).toBe('0 pcs');
  expect(shortage).toBe('80 pcs');
  expect(withSafety).toBe('110 pcs');
  expect((await row('LUB-GRS-EP2')).slice(-2)).toEqual(['None', 'None']);
  expect(screen.getByText('Confirmed, 1 material short')).toBeInTheDocument();
  expect(screen.getByText(/deliveries due before 20 Jan 2037/)).toBeInTheDocument();
});

test('what explains a number is shown with it', async () => {
  const order = { po_id: 5, number: 'PO-0005', quantity: '50', is_late: false };
  api(PLANNER, CONFIRMED, {
    [`GET ${PLANS}/7/requirements`]: [
      200,
      requirements({
        reserved_for_others: '40',
        wanted_by_others: '60',
        requested_quantity: '25',
        incoming_quantity: '60',
        incoming_orders: [
          { ...order, expected_date: '2037-01-10' },
          { ...order, po_id: 4, number: 'PO-0004', expected_date: '2026-12-20', is_late: true },
        ],
      }),
    ],
  });
  openApp(`${PLANS}/7`);
  const cells = await row('BRG-6205');
  expect(cells[3]).toBe('120 pcs40 pcs held for other plansOther plans want 60 pcs');
  expect(cells[4]).toBe('60 pcsPO-0005, 10 Jan 2037PO-0004, late');
  expect(cells[6]).toBe('110 pcs25 pcs requested');
});

test('a requisition starts with what is short', async () => {
  const requisition = { requisition_id: 8, number: 'PR-0008' };
  const requests = api(PLANNER, CONFIRMED, {
    'POST /procurement/requisitions': [201, requisition],
  });
  openApp(`${PLANS}/7`);
  await click('Request what is short');
  await heading('New requisition');
  expect(screen.getByLabelText('Why is this needed?')).toHaveValue('Materials for PP-0007');
  expect(screen.getByText('BRG-6205')).toBeInTheDocument();
  expect(screen.getAllByLabelText('Quantity')).toHaveLength(1); // The grease is not short.
  await click('Save draft');
  await waitFor(() => expect(sent(requests, 'POST /procurement/requisitions')).toHaveLength(1));
  expect(sent(requests, 'POST /procurement/requisitions')[0].body).toEqual({
    justification: 'Materials for PP-0007',
    needed_by: '2037-01-19',
    items: [{ material_id: 3, quantity: '110', preferred_supplier_id: null, estimated_unit_price: null }],
  });
});

test('all shortages can be requested together', async () => {
  const seal = {
    ...SHORTAGE,
    material_id: 5,
    material_code: 'SEA-MEC-25',
    shortage: '0',
    shortage_with_safety_stock: '15',
    to_request_quantity: '5',
    requested_quantity: '10',
    short_from: null,
    plans: [SHORTAGE.plans[1]],
  };
  const covered = { ...seal, material_id: 6, material_code: 'CST-CAS-50', to_request_quantity: '0' };
  api(PLANNER, CONFIRMED, { 'GET /production/shortages': page(SHORTAGE, seal, covered) });
  openApp('/production/shortages');
  expect((await row('BRG-6205')).slice(1)).toEqual([
    '200 pcs',
    '120 pcs',
    '0 pcs',
    '80 pcs',
    '110 pcsRequest 110 pcs',
    '20 Jan 2037PP-0007PP-0009',
  ]);
  expect((await row('SEA-MEC-25')).slice(-2)).toEqual([
    '15 pcs10 pcs requestedRequest 5 pcs',
    'Safety stock onlyPP-0009',
  ]);
  expect(screen.getByRole('link', { name: 'Shortages (3)' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /of CST-CAS-50/ })).not.toBeInTheDocument();

  await click('Request all 2');
  await heading('New requisition');
  expect(screen.getByLabelText('Why is this needed?')).toHaveValue('Materials for PP-0007, PP-0009');
  // PP-0009 starts on 12 January, but nothing is short before PP-0007 starts on the 20th.
  expect(screen.getByLabelText('Needed by')).toHaveValue('2037-01-19');
  expect(screen.getAllByLabelText('Quantity').map((field) => field.value)).toEqual(['110', '5']);
  await click('Cancel');
  await heading('Shortages');

  await click('Request 5 pcs of SEA-MEC-25');
  await heading('New requisition');
  expect(screen.getByLabelText('Needed by')).toHaveValue('2037-01-11');
});

test('a manager sees shortages first, but does not request', async () => {
  api(MANAGER, CONFIRMED);
  openApp('/production');
  await heading('Shortages');
  await row('BRG-6205');
  expect(screen.queryByRole('button', { name: /Request/ })).not.toBeInTheDocument();
});

// The life of a plan

test('a plan is confirmed as it was on screen', async () => {
  const requests = api(PLANNER, DRAFT, { [`POST ${PLANS}/7/confirm`]: [200, CONFIRMED] });
  openApp(`${PLANS}/7`);
  await click('Confirm plan');
  await user.click((await inDialog()).getByRole('button', { name: 'Confirm plan' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(sent(requests, `POST ${PLANS}/7/confirm`)[0].body).toEqual({ version: 3 });
  // A draft is not short of anything yet, so nobody should buy for it.
  expect(screen.queryByRole('button', { name: 'Request what is short' })).not.toBeInTheDocument();
});

test('a draft without a BOM says what to do', async () => {
  const problem = 'KRS-MB-50 has no active BOM on 20 January 2037.';
  api(PLANNER, DRAFT, {
    [`GET ${PLANS}/7/requirements`]: [200, { plan_id: 7, bom_id: null, bom_version: null, problem, items: [] }],
  });
  openApp(`${PLANS}/7`);
  expect(await screen.findByText(/has no active BOM on 20 January 2037/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: "product's page" })).toHaveAttribute('href', '/production/products/6');
});

test('starting too early explains what is missing', async () => {
  const message = 'Not reserved yet: 80 pcs BRG-6205.';
  api(
    PLANNER,
    { ...CONFIRMED, actions: ['start', 'release', 'cancel'] },
    { [`POST ${PLANS}/7/start`]: error(409, 'not_reserved', message) },
  );
  openApp(`${PLANS}/7`);
  await click('Start production');
  await user.click((await inDialog()).getByRole('button', { name: 'Start production' }));
  expect(await screen.findByText(message)).toBeInTheDocument();
});

test('completing lists what goes back, and cancelling needs a reason', async () => {
  const requests = api(
    PLANNER,
    { ...STARTED, actions: ['complete', 'cancel'] },
    { [`POST ${PLANS}/7/cancel`]: [200, { ...STARTED, status: 'cancelled' }] },
  );
  openApp(`${PLANS}/7`);
  await click('Complete plan');
  const dialog = await inDialog();
  expect(dialog.getByText('BRG-6205, 120 pcs')).toBeInTheDocument();
  expect(dialog.getByText('LUB-GRS-EP2, 5 kg')).toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Cancel' }));

  await click('Cancel plan');
  await user.click((await inDialog()).getByRole('button', { name: 'Cancel plan' }));
  expect(await screen.findByText(/^Say why/)).toBeInTheDocument();
  await user.type(screen.getByLabelText('Reason'), 'The customer cancelled');
  await user.click((await inDialog()).getByRole('button', { name: 'Cancel plan' }));
  await waitFor(() => expect(sent(requests, `POST ${PLANS}/7/cancel`)).toHaveLength(1));
  expect(sent(requests, `POST ${PLANS}/7/cancel`)[0].body).toEqual({ reason: 'The customer cancelled' });
});

// The storekeeper

test('the storekeeper issues what is reserved, except what is left for later', async () => {
  const plan = { ...STARTED, actions: ['issue'] };
  let attempts = 0;
  const requests = api(STORE, plan, {
    [`POST ${PLANS}/7/issues`]: () => {
      attempts += 1;
      if (attempts > 1) return [201, plan];
      const problem = 'Only 3 kg are reserved here for this plan.';
      return error(422, 'validation_error', problem, { 'items.1.quantity': problem });
    },
  });
  openApp(`${PLANS}/7`);
  expect(await row('BRG-6205')).toEqual([
    'BRG-6205Ball bearing 6205',
    '200 pcs',
    '120 pcs80 pcs in WH-FAST40 pcs in WH-PROD',
    '80 pcs',
  ]);
  expect(sent(requests, `GET ${PLANS}/7/requirements`)).toHaveLength(0);
  expect(screen.queryByRole('link', { name: /Shortages/ })).not.toBeInTheDocument();

  await click('Issue materials');
  await heading('Issue materials for PP-0007');
  expect(screen.getByLabelText('Quantity of BRG-6205 from WH-FAST')).toHaveValue('80');
  await replaceText('Quantity of BRG-6205 from WH-PROD', '');
  await click('Issue materials');
  await waitFor(() => expect(screen.getByLabelText('Quantity of LUB-GRS-EP2 from WH-MAIN')).toBeInvalid());

  await replaceText('Quantity of LUB-GRS-EP2 from WH-MAIN', '3');
  const scrollTo = vi.spyOn(window, 'scrollTo');
  await click('Issue materials');
  await heading('PP-0007');
  expect(scrollTo).toHaveBeenCalledWith(0, 0);
  const [first, second] = sent(requests, `POST ${PLANS}/7/issues`);
  expect(second.body.items).toEqual([
    { material_id: 3, warehouse_id: 1, quantity: '80' },
    { material_id: 4, warehouse_id: 1, quantity: '3' },
  ]);
  expect(first.requestKey).toBeTruthy();
  expect(second.requestKey).toBe(first.requestKey);
});

test('there is no form when nothing is waiting to be issued', async () => {
  api(STORE, { ...STARTED, actions: [] });
  openApp(`${PLANS}/7/issue`);
  await heading('Nothing is waiting to be issued for PP-0007');
});

// Writing plans, products and BOMs

test('a new plan is checked before it is sent', async () => {
  const requests = api(PLANNER, DRAFT, { [`POST ${PLANS}`]: [201, DRAFT] });
  openApp(`${PLANS}/new?product=6`);
  await screen.findByRole('option', { name: /^KRS-MB-50/ });
  expect(screen.getByLabelText('Product')).toHaveValue('6');
  expect(screen.getByLabelText('Product')).toHaveAccessibleDescription('BOM version 2 applies today');
  await user.type(screen.getByLabelText('How many'), '2.5');
  await user.type(screen.getByLabelText('Production starts'), '2037-01-20');
  await user.type(screen.getByLabelText('Finished by'), '2037-01-19');
  await click('Save draft');
  expect(await screen.findByText('Enter a whole number, such as 100')).toBeInTheDocument();
  expect(sent(requests, `POST ${PLANS}`)).toHaveLength(0);

  await replaceText('How many', '1,000');
  await click('Save draft');
  expect(await screen.findByText('This is before the start')).toBeInTheDocument();
  await replaceText('Finished by', '2037-02-03');
  await click('Save draft');
  await heading('PP-0007');
  expect(sent(requests, `POST ${PLANS}`)[0].body).toEqual({
    product_id: 6,
    planned_quantity: 1000,
    start_date: '2037-01-20',
    due_date: '2037-02-03',
    note: null,
  });
});

test('a new BOM version starts as a copy of the last one', async () => {
  const active = { ...BOM, status: 'active', actions: ['retire'] };
  const requests = api(PLANNER, DRAFT, {
    [`GET ${BOMS}`]: page(active),
    [`GET ${BOMS}/12`]: [200, active],
    [`POST ${BOMS}`]: [201, { ...BOM, bom_id: 13, version: 3 }],
    [`GET ${BOMS}/13`]: [200, { ...BOM, bom_id: 13, version: 3 }],
  });
  openApp('/production/products/6');
  await click('New BOM version');
  await heading('New BOM version');
  expect(screen.getByText('This starts as a copy of version 2.')).toBeInTheDocument();
  expect(screen.getByLabelText('Applies from')).toHaveValue(today());
  await replaceText('Quantity of BRG-6205', '3');
  await click('Add another material');
  await user.type(screen.getByLabelText('Material'), 'brg-6205');
  await click('Save draft');
  expect(await screen.findByText('This material is already on the list')).toBeInTheDocument();
  const extra = screen.getAllByRole('button', { name: 'Remove BRG-6205' });
  await user.click(extra[extra.length - 1]);

  await replaceText('Scrap of LUB-GRS-EP2, %', '');
  await click('Save draft');
  await heading('BOM version 3');
  expect(sent(requests, `POST ${BOMS}`)[0].body).toEqual({
    product_id: 6,
    effective_from: today(),
    note: null,
    items: [
      { material_id: 3, quantity_per_unit: '3', scrap_percent: '0' },
      { material_id: 4, quantity_per_unit: '0.05', scrap_percent: '0' },
    ],
  });
});

test('a BOM is activated as it was on screen, and a draft blocks a second one', async () => {
  const requests = api(PLANNER, DRAFT, { [`POST ${BOMS}/12/activate`]: [200, BOM] });
  openApp('/production/products/6');
  await user.click(await screen.findByRole('link', { name: 'Version 2' }));
  expect((await row('LUB-GRS-EP2')).slice(1)).toEqual(['0.05 kg', '2.5%']);
  await click('Activate');
  await user.click((await inDialog()).getByRole('button', { name: 'Activate' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(sent(requests, `POST ${BOMS}/12/activate`)[0].body).toEqual({ revision: 4 });

  await user.click(screen.getByRole('link', { name: 'KRS-MB-50' }));
  await screen.findByRole('link', { name: 'Version 2' });
  expect(screen.queryByRole('button', { name: 'New BOM version' })).not.toBeInTheDocument();
});

test('a new product opens its page, where the BOM is written', async () => {
  const requests = api(PLANNER, DRAFT, { 'POST /products': [201, PRODUCT], [`GET ${BOMS}`]: page() });
  openApp('/production/products');
  await click('Add product');
  await user.type(screen.getByLabelText('Code'), 'krs-mb-50');
  await user.type(screen.getByLabelText('Name'), 'Krishna monoblock pump, 50 mm');
  await user.click((await inDialog()).getByRole('button', { name: 'Add product' }));
  await screen.findByText(/^No BOM yet/);
  expect(sent(requests, 'POST /products')[0].body).toEqual({
    product_code: 'KRS-MB-50',
    product_name: 'Krishna monoblock pump, 50 mm',
  });
});

// Elsewhere

test('stock shows which plan holds it', async () => {
  api(STORE, STARTED, {
    'GET /materials/3': [
      200,
      { ...BEARING, category: 'Bearings', standard_cost: null, safety_stock: '30', reorder_level: null, is_active: true },
    ],
    'GET /materials/3/stock': [
      200,
      {
        quantity_on_hand: '120',
        quantity_available: '40',
        is_below_safety_stock: false,
        warehouses: [
          {
            ...BEARING,
            warehouse_id: 1,
            warehouse_code: 'WH-FAST',
            quantity_on_hand: '120',
            quantity_reserved: '80',
            quantity_available: '40',
          },
        ],
        reservations: [
          { plan_id: 7, plan_number: 'PP-0007', start_date: '2037-01-20', warehouse_code: 'WH-FAST', quantity: '80' },
        ],
      },
    ],
  });
  openApp('/materials/3');
  const link = await screen.findByRole('link', { name: 'PP-0007' });
  expect(link).toHaveAttribute('href', `${PLANS}/7`);
  expect(link.closest('li')).toHaveTextContent('PP-0007: 80 pcs in WH-FAST');
  await click('Issue BRG-6205 in WH-FAST');
  expect((await inDialog()).getByText(/available/)).toHaveTextContent(
    '40 pcs available in WH-FAST, and 80 pcs reserved for production plans.',
  );
});
