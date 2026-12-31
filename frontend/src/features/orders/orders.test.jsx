import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { today } from '../../lib/format.js';
import { ADMIN, error, fakeApi, openApp, session } from '../../test/fakeApi.js';

const person = (name, role, permissions) => ({
  user_id: 9,
  name,
  email: 'someone@example.com',
  role_name: role,
  permissions,
});
const OFFICER = person('Divya Deshmukh', 'Procurement Officer', [
  'stock.view',
  'requisition.create',
  'supplier.view_prices',
  'purchase_order.manage',
]);
const STORE = person('Vikram Shinde', 'Store/Warehouse Executive', ['stock.view', 'stock.move']);
const MANAGER = person('Rohan Kulkarni', 'Procurement Manager', ['requisition.approve', 'supplier.view_prices']);

const BEARING = { material_id: 3, material_code: 'BRG-6305', material_name: 'Ball bearing 6305', unit: 'pcs' };
const RING = { material_id: 4, material_code: 'SEA-ORG-50', material_name: 'O-ring 50 mm', unit: 'pcs' };
const MOTOR = { material_id: 5, material_code: 'ELE-MOT-1.5', material_name: 'Motor 1.5 kW', unit: 'pcs' };
const approved = (material, req_item_id, quantity, price, supplier) => ({
  ...material,
  req_item_id,
  quantity,
  remaining_quantity: quantity,
  estimated_unit_price: price,
  value: String(quantity * price),
  preferred_supplier_id: supplier?.supplier_id ?? null,
  preferred_supplier_name: supplier?.name ?? null,
  quotations: [],
});
const SAHYADRI = { supplier_id: 6, name: 'Sahyadri Bearings' };
const VIDYUT = { supplier_id: 7, name: 'Vidyut Electricals' };
const REQUISITION = {
  requisition_id: 5,
  number: 'PR-0005',
  status: 'approved',
  justification: 'Bearings for the January batch',
  needed_by: '2027-01-29',
  total_value: '51100',
  materials: ['BRG-6305', 'SEA-ORG-50', 'ELE-MOT-1.5'],
  requested_by_name: 'Asha Patil',
  created_at: '2026-12-28T10:00:00Z',
  waiting_for: null,
  version: 2,
  items: [
    approved(BEARING, 11, '60', '310', SAHYADRI),
    approved(RING, 12, '100', '11', SAHYADRI),
    approved(MOTOR, 13, '4', '7850', VIDYUT),
  ],
  approvals: [],
  steps_if_submitted: [],
  actions: ['order', 'revise'],
  blocked_reason: null,
};

const ordered = (material, po_item_id, req_item_id, quantity, price, progress) => ({
  ...material,
  po_item_id,
  req_item_id,
  quantity,
  unit_price: price,
  value: price && String(quantity * price),
  accepted_quantity: '0',
  rejected_quantity: '0',
  waiting_quantity: '0',
  due_quantity: quantity,
  receivable_quantity: quantity,
  ...progress,
});
const DRAFT = {
  po_id: 8,
  number: 'PO-0008',
  status: 'draft',
  requisition_id: 5,
  requisition_number: 'PR-0005',
  ...{ supplier_id: 6, supplier_name: 'Sahyadri Bearings' },
  ...{ warehouse_id: 2, warehouse_code: 'WH-FAST', warehouse_name: 'Fast moving parts' },
  expected_date: '2027-01-20',
  is_late: false,
  total_value: '18600',
  materials: ['BRG-6305'],
  created_at: '2026-12-29T10:00:00Z',
  sent_at: null,
  version: 3,
  note: null,
  created_by_name: 'Divya Deshmukh',
  ended_at: null,
  end_reason: null,
  items: [ordered(BEARING, 21, 11, '60', '310')],
  receipts: [],
  actions: ['send', 'edit', 'cancel'],
};
const DELIVERY = {
  receipt_id: 31,
  number: 'GR-0031',
  status: 'pending_inspection',
  po_id: 8,
  po_number: 'PO-0008',
  supplier_name: 'Sahyadri Bearings',
  warehouse_id: 2,
  warehouse_code: 'WH-FAST',
  warehouse_name: 'Fast moving parts',
  received_on: '2026-12-30',
  delivery_note: 'Challan 118',
  received_by_name: 'Vikram Shinde',
  created_at: '2026-12-30T10:00:00Z',
  inspected_by_name: null,
  inspected_at: null,
  items: [
    {
      ...BEARING,
      receipt_item_id: 41,
      po_item_id: 21,
      quantity: '50',
      accepted_quantity: null,
      rejected_quantity: null,
      reason: null,
    },
  ],
};
const INSPECTED = {
  ...DELIVERY,
  status: 'completed',
  inspected_by_name: 'Vikram Shinde',
  inspected_at: '2026-12-30T11:00:00Z',
  items: [{ ...DELIVERY.items[0], accepted_quantity: '45', rejected_quantity: '5', reason: 'Rust' }],
};
const SENT = { ...DRAFT, status: 'sent', sent_at: '2026-12-29T11:00:00Z', actions: ['cancel'] };
const PARTLY = {
  ...SENT,
  status: 'partially_received',
  items: [
    ordered(BEARING, 21, 11, '60', '310', {
      accepted_quantity: '45',
      rejected_quantity: '5',
      due_quantity: '15',
      receivable_quantity: '15',
    }),
  ],
  receipts: [INSPECTED],
  actions: ['close'],
};
const withoutPrices = (order) => ({
  ...order,
  total_value: null,
  items: order.items.map((item) => ({ ...item, unit_price: null, value: null })),
});

const WAREHOUSE = { warehouse_id: 2, warehouse_code: 'WH-FAST', warehouse_name: 'Fast moving parts' };
const REQUISITIONS = '/procurement/requisitions';
const ORDERS = '/procurement/purchase-orders';
const RECEIPTS = '/procurement/receipts';
const page = (...items) => [200, { items, total: items.length, page: 1, page_size: 25 }];

const api = (user, order, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    [`GET ${REQUISITIONS}`]: page(REQUISITION),
    [`GET ${REQUISITIONS}/5`]: [200, REQUISITION],
    [`GET ${ORDERS}`]: page(order),
    [`GET ${ORDERS}/8`]: [200, order],
    [`GET ${RECEIPTS}`]: page(DELIVERY),
    'GET /warehouses': page(WAREHOUSE),
    'GET /suppliers': page(SAHYADRI, VIDYUT, { supplier_id: 9, name: 'Panchganga Traders' }),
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

afterEach(() => {
  cleanup();
  endSession();
});

// Ordering

test('an order starts with everything approved from one supplier', async () => {
  const requests = api(OFFICER, DRAFT, { [`POST ${ORDERS}`]: [201, DRAFT] });
  openApp(`${REQUISITIONS}/5`);
  await click('Create order');
  await heading('New order');

  expect(screen.getByLabelText('Supplier')).toHaveDisplayValue('Sahyadri Bearings');
  expect(screen.getByLabelText('Quantity of BRG-6305')).toHaveValue('60');
  const price = screen.getByLabelText('Price per piece of BRG-6305');
  expect(price).toHaveAccessibleDescription('At most ₹310.00');
  expect(screen.queryByLabelText('Quantity of ELE-MOT-1.5')).not.toBeInTheDocument();
  expect(screen.getByText(/^1 other material was approved from another supplier/)).toBeInTheDocument();
  await click('Save draft');
  expect(await screen.findByText('Choose a warehouse', { selector: 'p' })).toBeInTheDocument();
  expect(screen.getByText('Choose a date')).toBeInTheDocument();

  await user.selectOptions(screen.getByLabelText('Deliver to'), '2');
  await user.type(screen.getByLabelText('Expected on'), '2027-01-20');
  await replaceText('Quantity of BRG-6305', '50');
  await click('Save draft');
  await heading('PO-0008');
  expect(sent(requests, `POST ${ORDERS}`)[0].body).toEqual({
    requisition_id: 5,
    supplier_id: 6,
    warehouse_id: 2,
    expected_date: '2027-01-20',
    note: null,
    items: [
      { req_item_id: 11, quantity: '50', unit_price: '310' },
      { req_item_id: 12, quantity: '100', unit_price: '11' },
    ],
  });
});

test('a problem with an order line shows at that line, also when lines were left out', async () => {
  const problem = 'Only 80 pcs are left to order.';
  const requests = api(OFFICER, DRAFT, {
    [`POST ${ORDERS}`]: error(422, 'validation_error', 'Some fields are not valid.', {
      'items.0.quantity': problem,
    }),
  });
  openApp('/procurement/orders/new?requisition=5');
  await screen.findByRole('option', { name: 'WH-FAST, Fast moving parts' });
  await user.selectOptions(screen.getByLabelText('Deliver to'), '2');
  await user.type(screen.getByLabelText('Expected on'), '2027-01-20');
  await replaceText('Quantity of BRG-6305', '');
  await replaceText('Quantity of SEA-ORG-50', '');
  await click('Save draft');
  expect(await screen.findByText('Enter a quantity for at least one material')).toBeInTheDocument();
  expect(sent(requests, `POST ${ORDERS}`)).toHaveLength(0);

  await replaceText('Quantity of SEA-ORG-50', '100');
  await click('Save draft');
  await waitFor(() => expect(screen.getByLabelText('Quantity of SEA-ORG-50')).toBeInvalid());
  expect(screen.getByText(problem)).toBeInTheDocument();
  expect(screen.getByLabelText('Quantity of BRG-6305')).toBeValid();
  expect(sent(requests, `POST ${ORDERS}`)[0].body.items).toHaveLength(1);
});

test('a line that was approved without a supplier can go to any of them', async () => {
  const open = { ...REQUISITION, items: [approved(BEARING, 11, '60', '310', null)] };
  api(OFFICER, DRAFT, { [`GET ${REQUISITIONS}/5`]: [200, open] });
  openApp('/procurement/orders/new?requisition=5');
  expect(await screen.findByRole('option', { name: 'Panchganga Traders' })).toBeInTheDocument();
  expect(screen.getByLabelText('Supplier')).toHaveDisplayValue('Choose a supplier');
});

test('a requisition with nothing left to order says so', async () => {
  const ordered = { ...REQUISITION, status: 'ordered', actions: [] };
  api(OFFICER, DRAFT, { [`GET ${REQUISITIONS}/5`]: [200, ordered] });
  openApp('/procurement/orders/new?requisition=5');
  expect(await heading('Nothing in PR-0005 can be ordered')).toBeInTheDocument();
});

test('editing a draft may keep what is already on it', async () => {
  const items = [{ ...REQUISITION.items[0], remaining_quantity: '10' }, REQUISITION.items[1]];
  const order = { ...DRAFT, items: [ordered(BEARING, 21, 11, '50', '300')] };
  const requests = api(OFFICER, order, {
    [`GET ${REQUISITIONS}/5`]: [200, { ...REQUISITION, items }],
    [`PUT ${ORDERS}/8`]: [200, order],
  });
  openApp('/procurement/orders/8');
  await click('Edit');
  await heading('Edit PO-0008');
  await waitFor(() => expect(screen.getByLabelText('Deliver to')).toHaveDisplayValue(/^WH-FAST/));
  expect(screen.getByLabelText('Quantity of BRG-6305')).toHaveValue('50');
  expect(screen.getByLabelText('Quantity of BRG-6305')).toHaveAccessibleDescription('At most 60 pcs');
  expect(screen.getByLabelText('Quantity of SEA-ORG-50')).toHaveValue('');
  await replaceText('Quantity of BRG-6305', '60');
  await click('Save changes');
  await heading('PO-0008');
  expect(sent(requests, `PUT ${ORDERS}/8`)[0].body).toMatchObject({
    version: 3,
    items: [{ req_item_id: 11, quantity: '60', unit_price: '300' }],
  });
});

test('a draft waits while its requisition is revised', async () => {
  const reopened = { ...REQUISITION, status: 'draft', actions: ['edit'] };
  api(OFFICER, DRAFT, { [`GET ${REQUISITIONS}/5`]: [200, reopened] });
  openApp('/procurement/orders/8/edit');
  expect(await heading('PO-0008 has to wait')).toBeInTheDocument();
});

test('sending an order sends the version that was on screen', async () => {
  const requests = api(OFFICER, DRAFT, {
    [`POST ${ORDERS}/8/send`]: error(409, 'not_ready', 'The expected date has passed. Change it first.'),
  });
  openApp('/procurement/orders/8');
  await click('Mark as sent');
  const dialog = await inDialog();
  expect(dialog.getByText(/IndusIQ does not send it for you/)).toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Mark as sent' }));
  expect(await dialog.findByText('The expected date has passed. Change it first.')).toBeInTheDocument();
  expect(sent(requests, `POST ${ORDERS}/8/send`)[0].body).toEqual({ version: 3 });
});

test('cancelling a sent order needs a reason, dropping a draft does not', async () => {
  const requests = api(OFFICER, SENT, { [`POST ${ORDERS}/8/cancel`]: [200, SENT] });
  openApp('/procurement/orders/8');
  await click('Cancel order');
  let dialog = await inDialog();
  await user.click(dialog.getByRole('button', { name: 'Cancel order' }));
  expect(await dialog.findByText('Say why, so that others understand it later')).toBeInTheDocument();
  await user.type(dialog.getByLabelText('Reason'), 'Found it cheaper');
  await user.click(dialog.getByRole('button', { name: 'Cancel order' }));
  await waitFor(() =>
    expect(sent(requests, `POST ${ORDERS}/8/cancel`)[0]?.body).toEqual({ reason: 'Found it cheaper' }),
  );
  cleanup();
  endSession();

  api(OFFICER, DRAFT);
  openApp('/procurement/orders/8');
  await click('Cancel order');
  dialog = await inDialog();
  expect(dialog.getByLabelText('Reason, if there is one')).toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Go back' }));
});

test('closing early lists what did not come', async () => {
  api(OFFICER, PARTLY);
  openApp('/procurement/orders/8');
  await click('Close order');
  const dialog = await inDialog();
  expect(dialog.getByText('BRG-6305, 15 pcs')).toBeInTheDocument();
  expect(dialog.getByLabelText('Reason')).toBeInTheDocument();
});

// Receiving and inspecting

test('the order shows the balance due, and prices only to those who may see them', async () => {
  api(STORE, withoutPrices({ ...PARTLY, actions: ['receive'] }));
  openApp('/procurement/orders/8');
  const materials = within(await screen.findByRole('region', { name: 'Materials' }));
  const cells = materials.getAllByRole('cell').map((cell) => cell.textContent);
  expect(cells.slice(1)).toEqual(['60 pcs', '45 pcs', '5 pcs', '0 pcs', '15 pcs']);
  expect(screen.getByText('BRG-6305, 50 pcs, of which 5 pcs rejected: Rust')).toBeInTheDocument();
  expect(screen.queryByText('Total value')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Print' })).not.toBeInTheDocument();
  // The storekeeper cannot open requisitions, so this is no link.
  expect(screen.getByText('PR-0005').closest('a')).toBeNull();
  cleanup();
  endSession();

  api(OFFICER, PARTLY);
  openApp('/procurement/orders/8');
  expect(await screen.findByText('₹310.00 per piece')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'PR-0005' })).toBeInTheDocument();
});

test('recording a delivery twice after a lost connection uses one request key', async () => {
  const order = withoutPrices({
    ...SENT,
    items: [
      ordered(BEARING, 21, 11, '60', null),
      ordered(RING, 22, 12, '100', null, { receivable_quantity: '105' }),
    ],
    actions: ['receive'],
  });
  let isDown = true;
  const requests = api(STORE, order, {
    [`GET ${RECEIPTS}/31`]: [200, DELIVERY],
    [`POST ${ORDERS}/8/receipts`]: () => {
      const answer = isDown ? error(503, 'unavailable', 'Try again.') : [201, DELIVERY];
      isDown = false;
      return answer;
    },
  });
  openApp('/procurement/orders/8');
  await click('Record a delivery');
  await heading('Delivery for PO-0008');
  await waitFor(() => expect(screen.getByLabelText('Warehouse')).toHaveDisplayValue(/^WH-FAST/));
  expect(screen.getByLabelText('Quantity of SEA-ORG-50')).toHaveAccessibleDescription(
    '100 pcs still due, at most 105 pcs',
  );
  await click('Record delivery');
  expect(await screen.findByText('Enter a quantity for at least one material')).toBeInTheDocument();

  await user.type(screen.getByLabelText('Quantity of BRG-6305'), '50');
  await user.type(screen.getByLabelText('Delivery note number'), 'Challan 118');
  await click('Record delivery');
  expect(await screen.findByText('Try again.')).toBeInTheDocument();
  await click('Record delivery');
  await heading('GR-0031');
  const [first, second] = sent(requests, `POST ${ORDERS}/8/receipts`);
  expect(first.body).toEqual({
    warehouse_id: 2,
    received_on: today(),
    delivery_note: 'Challan 118',
    items: [{ po_item_id: 21, quantity: '50' }],
  });
  expect(first.requestKey).toMatch(/^[\da-f-]{8,}$/);
  expect(second.requestKey).toBe(first.requestKey);
});

test('an inspection asks what is wrong only with rejected goods', async () => {
  let current = DELIVERY;
  const requests = api(STORE, PARTLY, {
    [`GET ${RECEIPTS}/31`]: () => [200, current],
    [`POST ${RECEIPTS}/31/inspect`]: () => {
      current = INSPECTED;
      return [200, INSPECTED];
    },
  });
  openApp('/procurement/deliveries/31');
  const accepted = await screen.findByLabelText('Accepted of BRG-6305');
  await click('Finish inspection');
  expect(await screen.findByText('Enter a quantity, such as 30')).toBeInTheDocument();
  await user.type(accepted, '51');
  await click('Finish inspection');
  expect(await screen.findByText('More than what arrived')).toBeInTheDocument();
  await user.clear(accepted);
  await user.type(accepted, '50');
  expect(screen.queryByLabelText(/^What is wrong/)).not.toBeInTheDocument();
  await user.clear(accepted);
  await user.type(accepted, '45');
  await click('Finish inspection');
  expect(await screen.findByText('Say what is wrong with them')).toBeInTheDocument();
  await user.type(screen.getByLabelText('What is wrong with the other 5 pcs?'), 'Rust');
  await click('Finish inspection');

  expect(await screen.findByText('Added to stock')).toBeInTheDocument();
  expect(screen.getByText('Inspected')).toBeInTheDocument();
  expect(sent(requests, `POST ${RECEIPTS}/31/inspect`)).toHaveLength(1);
  expect(sent(requests, `POST ${RECEIPTS}/31/inspect`)[0].body).toEqual({
    items: [{ receipt_item_id: 41, accepted_quantity: '45', reason: 'Rust' }],
  });
});

test('only people who move stock can inspect', async () => {
  api(OFFICER, PARTLY, { [`GET ${RECEIPTS}/31`]: [200, DELIVERY] });
  openApp('/procurement/deliveries/31');
  expect(await screen.findByText('Waiting for inspection')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Finish inspection' })).not.toBeInTheDocument();
});

// Finding the way

test('procurement opens where each role works', async () => {
  api(STORE, SENT);
  openApp('/procurement');
  await heading('Orders');
  expect(await screen.findByRole('link', { name: 'Deliveries (1)' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Requisitions' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: 'Deliveries (1)' }));
  expect(await screen.findByRole('link', { name: 'GR-0031' })).toBeInTheDocument();
  cleanup();
  endSession();

  api(OFFICER, SENT);
  openApp('/procurement');
  await heading('Requisitions');
  cleanup();
  endSession();

  api(MANAGER, SENT);
  openApp('/procurement');
  await heading('To approve');
});

test('late orders stand out and can be filtered', async () => {
  const requests = api(OFFICER, { ...SENT, is_late: true });
  openApp('/procurement/orders');
  expect(await screen.findByText('Sent, late')).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText('Delivery date'), 'true');
  await waitFor(() => expect(sent(requests, `GET ${ORDERS}`).at(-1).params).toEqual({ late: 'true' }));
});

test('a requisition lists its orders, and revising an approved one asks first', async () => {
  const requests = api(OFFICER, SENT, { [`POST ${REQUISITIONS}/5/revise`]: [200, REQUISITION] });
  openApp(`${REQUISITIONS}/5`);
  const orders = within(await screen.findByRole('region', { name: 'Orders' }));
  expect(orders.getByRole('link', { name: 'PO-0008' })).toHaveAttribute('href', '/procurement/orders/8');
  expect(screen.getByRole('columnheader', { name: 'Still to order' })).toBeInTheDocument();
  await click('Revise');
  const dialog = await inDialog();
  expect(sent(requests, `POST ${REQUISITIONS}/5/revise`)).toHaveLength(0);
  await user.click(dialog.getByRole('button', { name: 'Revise' }));
  await waitFor(() => expect(sent(requests, `POST ${REQUISITIONS}/5/revise`)).toHaveLength(1));
});

// The printed order and the settings

test('the printed order names both companies and has no menu', async () => {
  const content = {
    order: DRAFT,
    buyer: { name: null, address: null },
    supplier: { name: 'Sahyadri Bearings', address: 'MIDC Bhosari, Pune', contact_person: 'Anita Kale' },
    deliver_to: { name: 'Fast moving parts', address: 'Chakan' },
    payment_terms: '30 days from invoice',
  };
  const answers = { [`GET ${ORDERS}/8/document`]: () => [200, content] };
  api(OFFICER, DRAFT, answers);
  openApp('/procurement/orders/8/print');
  await heading('Purchase order');
  expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument();
  expect(screen.getByText('Draft, not sent yet')).toBeInTheDocument();
  expect(screen.getByText(/^Your company name is missing/)).toBeInTheDocument();
  expect(screen.getByText('Payment: 30 days from invoice')).toBeInTheDocument();
  expect(screen.getAllByText('₹18,600.00')).toHaveLength(2);
  expect(document.title).toBe('PO-0008 Sahyadri Bearings');
  cleanup();
  endSession();

  content.buyer = { name: 'Torna Pumps', address: 'MIDC Chakan, Pune' };
  content.order = SENT;
  api(OFFICER, SENT, answers);
  openApp('/procurement/orders/8/print');
  expect(await screen.findByText('Torna Pumps')).toBeInTheDocument();
  expect(screen.queryByText(/^Your company name is missing/)).not.toBeInTheDocument();
  expect(screen.queryByText('Draft, not sent yet')).not.toBeInTheDocument();
});

test('the administrator enters the company and the allowed extra', async () => {
  const weights = {
    score_weight_delivery: '35',
    score_weight_quality: '30',
    score_weight_cost: '20',
    score_weight_reliability: '15',
  };
  const settings = { company_name: null, company_address: null, over_receipt_percent: '0', ...weights };
  const requests = api(ADMIN, DRAFT, { 'GET /settings': [200, settings], 'PUT /settings': [200, settings] });
  openApp('/admin/settings');
  await user.type(await screen.findByLabelText('Company name'), 'Torna Pumps');
  await replaceText('Extra goods that may be received, in percent', '60');
  await click('Save changes');
  expect(await screen.findByText('Enter 50 or less')).toBeInTheDocument();
  await replaceText('Extra goods that may be received, in percent', '2.5');
  await click('Save changes');
  await waitFor(() =>
    expect(sent(requests, 'PUT /settings')[0]?.body).toEqual({
      company_name: 'Torna Pumps',
      company_address: null,
      over_receipt_percent: '2.5',
      ...weights,
    }),
  );
});

test('a movement links to the delivery it came from', async () => {
  const movement = {
    ...BEARING,
    movement_id: 1,
    movement_type: 'receipt',
    quantity: '45',
    balance_after: '53',
    reason: 'Delivered for PO-0008',
    reference_type: 'goods_receipt',
    reference_id: 'GR-0031',
    warehouse_code: 'WH-FAST',
    user_name: 'Vikram Shinde',
    created_at: '2026-12-30T11:00:00Z',
  };
  const answers = { 'GET /inventory/movements': page(movement) };
  api(STORE, SENT, answers);
  openApp('/inventory/movements');
  expect(await screen.findByRole('link', { name: 'GR-0031' })).toHaveAttribute(
    'href',
    '/procurement/deliveries?search=GR-0031',
  );
  cleanup();
  endSession();

  api(person('Ketan Deshpande', 'Management Viewer', ['stock.view']), SENT, answers);
  openApp('/inventory/movements');
  expect((await screen.findByText(/GR-0031/)).closest('a')).toBeNull();
});
