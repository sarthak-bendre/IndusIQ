import { focusManager } from '@tanstack/react-query';
import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { ADMIN, error, fakeApi, openApp, page, session } from '../../test/fakeApi.js';

const person = (name, role, permissions) => ({
  user_id: 9,
  name,
  email: 'someone@example.com',
  role_name: role,
  permissions,
});
const PLANNER = person('Asha Patil', 'Production Planner', ['stock.view', 'requisition.create']);
const OFFICER = person('Divya Deshmukh', 'Procurement Officer', [
  'stock.view',
  'requisition.create',
  'supplier.view_prices',
]);
const MANAGER = person('Rohan Kulkarni', 'Procurement Manager', ['requisition.approve', 'supplier.view_prices']);

const PATH = '/procurement/requisitions';
const QUOTATION = {
  quotation_id: 21,
  supplier_id: 4,
  supplier_name: 'Panchganga Traders',
  reference: 'PT-57',
  unit_price: '168',
  value: '16800',
  lead_time_days: 4,
  min_order_quantity: '200',
  valid_until: '2020-01-31',
  is_chosen: false,
};
const ITEM = {
  req_item_id: 11,
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  unit: 'pcs',
  quantity: '100',
  estimated_unit_price: '180',
  value: '18000',
  preferred_supplier_id: null,
  preferred_supplier_name: null,
  quotations: [QUOTATION],
};
const DRAFT = {
  requisition_id: 5,
  number: 'PR-0005',
  status: 'draft',
  justification: 'Bearings for the next batch',
  needed_by: '2027-01-29',
  total_value: '18000',
  materials: ['BRG-6205'],
  requested_by: 9,
  requested_by_name: 'Asha Patil',
  created_at: '2026-12-30T10:00:00Z',
  submitted_at: null,
  waiting_for: null,
  version: 3,
  items: [ITEM],
  approvals: [],
  steps_if_submitted: ['Procurement Manager'],
  actions: ['edit'],
  blocked_reason: null,
};
const step = (values) => ({
  document_version: 4,
  step_number: 1,
  role_name: 'Procurement Manager',
  decision: 'pending',
  approver_name: null,
  comment: null,
  decided_at: null,
  ...values,
});
const SUBMITTED = {
  ...DRAFT,
  status: 'submitted',
  version: 4,
  total_value: '120000',
  waiting_for: 'Procurement Manager',
  approvals: [step(), step({ step_number: 2, role_name: 'Finance Manager', decision: 'waiting' })],
  steps_if_submitted: [],
  actions: ['decide'],
};
const OFFER = {
  supplier_id: 4,
  supplier_name: 'Panchganga Traders',
  supplier_is_active: true,
  material_id: 3,
  unit: 'pcs',
  unit_price: '168',
  lead_time_days: 4,
  min_order_quantity: '100',
  pack_size: '50',
  is_active: true,
};
const MATERIAL = { material_id: 3, material_code: 'BRG-6205', material_name: 'Ball bearing 6205', unit: 'pcs' };

const api = (user, requisition, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    [`GET ${PATH}`]: page(requisition ?? DRAFT),
    [`GET ${PATH}/5`]: [200, requisition],
    'GET /materials': page(MATERIAL),
    'GET /materials/3/suppliers': page(OFFER),
    'GET /suppliers': page({ supplier_id: 4, name: 'Panchganga Traders' }, { supplier_id: 6, name: 'Sahyadri Bearings' }),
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

test('writing a requisition: a chosen supplier fills in the price', async () => {
  const requests = api(OFFICER, DRAFT, { [`POST ${PATH}`]: [201, DRAFT] });
  openApp(`${PATH}/new`);
  await click('Save draft');
  expect(await screen.findByText('Say why this is needed')).toBeInTheDocument();
  expect(screen.getByText('Choose a material from the list')).toBeInTheDocument();
  expect(screen.getByText('Enter a quantity, such as 30')).toBeInTheDocument();
  expect(sent(requests, `POST ${PATH}`)).toHaveLength(0);

  await user.type(screen.getByLabelText('Why is this needed?'), 'Bearings for the next batch');
  await user.type(screen.getByLabelText('Material'), 'brg-6205');
  await user.type(screen.getByLabelText('Quantity'), '1,000');
  await screen.findByRole('option', { name: 'Panchganga Traders, ₹168.00, 4 days' });
  await user.selectOptions(screen.getByLabelText('Supplier, if you know one'), '4');
  expect(screen.getByLabelText('Price per piece')).toHaveValue('168');
  await click('Save draft');

  expect(await screen.findByRole('heading', { name: 'PR-0005' })).toBeInTheDocument();
  expect(sent(requests, `POST ${PATH}`)[0].body).toEqual({
    justification: 'Bearings for the next batch',
    needed_by: null,
    items: [{ material_id: 3, quantity: '1000', preferred_supplier_id: 4, estimated_unit_price: '168' }],
  });
});

test('another material starts without the supplier and price of the one before', async () => {
  const seal = { material_id: 8, material_code: 'SEA-MEC-25', material_name: 'Mechanical seal', unit: 'pcs' };
  const requests = api(OFFICER, DRAFT, {
    'GET /materials': page(MATERIAL, seal),
    'GET /materials/8/suppliers': page(),
    [`POST ${PATH}`]: [201, DRAFT],
  });
  openApp(`${PATH}/new?material=BRG-6205`);
  await screen.findByRole('option', { name: /^Panchganga Traders/ });
  await user.type(screen.getByLabelText('Why is this needed?'), 'Test');
  await user.type(screen.getByLabelText('Quantity'), '5');
  await user.selectOptions(screen.getByLabelText('Supplier, if you know one'), '4');
  await user.clear(screen.getByLabelText('Material'));
  await user.type(screen.getByLabelText('Material'), 'SEA-MEC-25');
  await waitFor(() =>
    expect(screen.getByLabelText('Material')).toHaveAccessibleDescription('Mechanical seal'),
  );
  await click('Save draft');
  await screen.findByRole('heading', { name: 'PR-0005' });
  expect(sent(requests, `POST ${PATH}`)[0].body.items).toEqual([
    { material_id: 8, quantity: '5', preferred_supplier_id: null, estimated_unit_price: null },
  ]);
});

test('the same material twice, and a problem the API finds, show on the right line', async () => {
  const requests = api(OFFICER, DRAFT, {
    [`POST ${PATH}`]: error(422, 'validation_error', 'x', { 'items.0.quantity': 'Use a whole number.' }),
  });
  openApp(`${PATH}/new?material=BRG-6205`);
  await user.type(await screen.findByLabelText('Why is this needed?'), 'Test');
  await user.type(screen.getByLabelText('Quantity'), '2.5');
  await click('Add another material');
  await user.type(screen.getAllByLabelText('Material')[1], 'BRG-6205');
  await user.type(screen.getAllByLabelText('Quantity')[1], '5');
  await click('Save draft');
  expect(await screen.findByText('This material is already on the list')).toBeInTheDocument();
  expect(sent(requests, `POST ${PATH}`)).toHaveLength(0);

  await user.click(screen.getAllByRole('button', { name: 'Remove BRG-6205' })[1]);
  await click('Save draft');
  expect(await screen.findByText('Use a whole number.')).toBeInTheDocument();
  expect(screen.getByLabelText('Quantity')).toHaveAccessibleDescription(/Use a whole number/);
});

test('a planner never meets a price', async () => {
  const hidden = {
    ...DRAFT,
    total_value: null,
    items: [
      { ...ITEM, estimated_unit_price: null, value: null, quotations: [{ ...QUOTATION, unit_price: null, value: null }] },
    ],
  };
  const requests = api(PLANNER, hidden, { [`PUT ${PATH}/5`]: [200, hidden] });
  openApp(`${PATH}/5`);
  expect(await screen.findByText('Panchganga Traders')).toBeInTheDocument();
  expect(document.body).not.toHaveTextContent(/₹|price|value/i);
  expect(screen.queryByRole('button', { name: /quotation|choose/i })).not.toBeInTheDocument();

  await click('Edit');
  const quantity = await screen.findByLabelText('Quantity');
  expect(screen.queryByLabelText(/price|supplier/i)).not.toBeInTheDocument();
  await user.clear(quantity);
  await user.type(quantity, '60');
  await click('Save changes');
  await screen.findByRole('heading', { name: 'PR-0005' });
  expect(sent(requests, `PUT ${PATH}/5`)[0].body).toEqual({
    version: 3,
    justification: DRAFT.justification,
    needed_by: '2027-01-29',
    items: [{ material_id: 3, quantity: '60', preferred_supplier_id: null, estimated_unit_price: null }],
  });
});

test('quotations are compared, with a warning where one does not fit', async () => {
  const chosen = { ...QUOTATION, quotation_id: 22, supplier_name: 'Konkan Parts', is_chosen: true, min_order_quantity: '20' };
  const draft = { ...DRAFT, items: [{ ...ITEM, quotations: [QUOTATION, { ...chosen, valid_until: null }] }] };
  const requests = api(OFFICER, draft, {
    [`POST ${PATH}/5/quotations/21/choose`]: [200, draft],
    [`POST ${PATH}/5/items/11/quotations`]: [201, draft],
  });
  openApp(`${PATH}/5`);
  const table = within(await screen.findByRole('region', { name: 'Quotations for BRG-6205' }));
  const [, cheap, other] = table.getAllByRole('row');
  expect(cheap).toHaveTextContent('More than requested');
  expect(cheap).toHaveTextContent('Expired');
  expect(other).not.toHaveTextContent('More than requested');
  expect(other).toHaveTextContent('Chosen');
  expect(within(other).queryByRole('button', { name: /^Choose/ })).not.toBeInTheDocument();
  await click('Choose Panchganga Traders for BRG-6205');
  await waitFor(() => expect(sent(requests, `POST ${PATH}/5/quotations/21/choose`)).toHaveLength(1));
  cleanup();

  // Suppliers that already quoted are not offered again, and usual terms are filled in.
  api(OFFICER, { ...DRAFT, items: [{ ...ITEM, quotations: [] }] }, {
    [`POST ${PATH}/5/items/11/quotations`]: error(409, 'already_added', 'x', { supplier_id: 'Already here.' }),
  });
  openApp(`${PATH}/5`);
  await click('Add quotation for BRG-6205');
  const dialog = await inDialog();
  await dialog.findByRole('option', { name: 'Panchganga Traders' });
  await user.selectOptions(dialog.getByLabelText('Supplier'), '4');
  await waitFor(() => expect(dialog.getByLabelText('Price per piece')).toHaveValue('168'));
  expect(dialog.getByLabelText('Minimum order in pcs')).toHaveValue('100');
  await user.click(dialog.getByRole('button', { name: 'Add quotation' }));
  expect(await dialog.findByText('Already here.')).toBeInTheDocument();
});

test('a manager opens what waits for them and approves the version on screen', async () => {
  let current = SUBMITTED;
  const requests = api(MANAGER, SUBMITTED, {
    [`GET ${PATH}/5`]: () => [200, current],
    [`POST ${PATH}/5/approve`]: error(409, 'changed_meanwhile', 'Someone changed this requisition.'),
  });
  openApp('/procurement');
  expect(await screen.findByRole('link', { name: 'To approve (1)' })).toBeInTheDocument();
  expect(sent(requests, `GET ${PATH}`).every(({ params }) => params.waiting_for_me)).toBe(true);
  await user.click(await screen.findByRole('link', { name: 'PR-0005' }));
  await click('Approve');
  const dialog = await inDialog();
  expect(dialog.getByText(/₹1,20,000\.00\. After you, it goes to the Finance Manager\./)).toBeInTheDocument();

  // The page reloads behind the open dialog and now shows something else.
  current = { ...SUBMITTED, version: 6, justification: 'Something else' };
  act(() => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
  });
  expect(await screen.findByText('Something else')).toBeInTheDocument();
  await user.click(dialog.getByRole('button', { name: 'Approve' }));
  expect(await dialog.findByText('Someone changed this requisition.')).toBeInTheDocument();
  expect(sent(requests, `POST ${PATH}/5/approve`)[0].body).toEqual({ version: 4, comment: null });
});

test('a rejection needs a reason', async () => {
  const requests = api(MANAGER, SUBMITTED, { [`POST ${PATH}/5/reject`]: [200, SUBMITTED] });
  openApp(`${PATH}/5`);
  await click('Reject');
  const dialog = await inDialog();
  await user.click(dialog.getByRole('button', { name: 'Reject' }));
  expect(await dialog.findByText('Say why, so it can be corrected')).toBeInTheDocument();
  await user.type(dialog.getByLabelText('Reason'), 'Buy half now');
  await user.click(dialog.getByRole('button', { name: 'Reject' }));
  await isClosed();
  expect(sent(requests, `POST ${PATH}/5/reject`).map(({ body }) => body)).toEqual([
    { version: 4, comment: 'Buy half now' },
  ]);
});

test('people see why they cannot approve their own requisition', async () => {
  const reason = 'You raised this requisition, so someone else must decide.';
  api(MANAGER, { ...SUBMITTED, actions: [], blocked_reason: reason });
  openApp(`${PATH}/5`);
  expect(await screen.findByText(reason)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /approve|reject/i })).not.toBeInTheDocument();
});

test('a revised requisition shows what was said before', async () => {
  const rejected = step({
    decision: 'rejected',
    approver_name: 'Rohan Kulkarni',
    comment: 'Buy half now',
    decided_at: '2026-12-30T11:00:00Z',
  });
  api(OFFICER, { ...DRAFT, version: 4, approvals: [rejected, step({ step_number: 2, decision: 'not_needed' })] });
  openApp(`${PATH}/5`);
  expect(await screen.findByText('Earlier decisions')).toBeInTheDocument();
  expect(screen.getByText('Buy half now')).toBeInTheDocument();
  expect(screen.getByText('After it is submitted, it needs the Procurement Manager.')).toBeInTheDocument();
  expect(screen.queryByText('Not asked')).not.toBeInTheDocument();
});

test('the administrator changes a limit', async () => {
  const rules = [
    { step_number: 1, role_id: 5, role_name: 'Procurement Manager', above_value: '0' },
    { step_number: 2, role_id: 6, role_name: 'Finance Manager', above_value: '100000' },
  ];
  const roles = [
    { role_id: 5, role_name: 'Procurement Manager', permissions: ['requisition.approve'] },
    { role_id: 6, role_name: 'Finance Manager', permissions: ['requisition.approve_high_value'] },
  ];
  const requests = fakeApi({
    'POST /auth/refresh': session(ADMIN),
    'GET /approval-rules': [200, rules],
    'GET /roles': [200, roles],
    'PUT /approval-rules': error(422, 'validation_error', 'x', { 'steps.1.above_value': 'Too low.' }),
  });
  openApp('/admin/approval-rules');
  const limit = await screen.findByLabelText('Only above, in rupees');
  expect(screen.getByRole('button', { name: 'Save changes' })).toBeDisabled();
  expect(within(screen.getByLabelText('First approval')).queryByText('Finance Manager')).not.toBeInTheDocument();
  await user.clear(limit);
  await click('Save changes');
  expect(await screen.findByText('Enter an amount, such as 180.50')).toBeInTheDocument();
  await user.type(limit, '50,000');
  await click('Save changes');
  expect(await screen.findByText('Too low.')).toBeInTheDocument();
  expect(sent(requests, 'PUT /approval-rules')[0].body).toEqual({
    steps: [
      { role_id: 5, above_value: '0' },
      { role_id: 6, above_value: '50000' },
    ],
  });
});

test('whoever approves sees what the material cost the last time', async () => {
  const last = {
    po_id: 39,
    number: 'PO-0039',
    supplier_name: 'Koyna Seals',
    sent_at: '2026-11-02T06:00:00Z',
    unit_price: '150',
  };
  const dearer = { ...ITEM, last_order: last, price_increase_percent: '20', is_price_increase: true };
  const cheaper = {
    ...ITEM,
    req_item_id: 12,
    material_code: 'BRG-6305',
    last_order: { ...last, unit_price: '190', number: 'PO-0035' },
    price_increase_percent: '-5.3',
    is_price_increase: false,
  };
  api(MANAGER, { ...DRAFT, status: 'submitted', items: [dearer, cheaper] });
  openApp('/procurement/requisitions/5');
  expect(await screen.findByText('20% more than the last time')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'PO-0039' })).toHaveAttribute('href', '/procurement/orders/39');
  expect(screen.getByText(/Last order ₹190.00/)).toBeInTheDocument();
  expect(screen.getAllByText(/more than the last time/)).toHaveLength(1);
});
