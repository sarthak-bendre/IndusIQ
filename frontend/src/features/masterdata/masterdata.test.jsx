import { focusManager } from '@tanstack/react-query';
import { act, cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { error, fakeApi, openApp, session } from '../../test/fakeApi.js';

const person = (role, permissions) => ({ user_id: 9, name: 'Sneha Pawar', email: 'sneha@example.com', role_name: role, permissions });
const ADMIN = person('Administrator', ['system.manage', 'material.manage', 'supplier.manage', 'stock.view']);
const PLANNER = person('Production Planner', ['stock.view']);
const BUYER = person('Procurement Officer', ['stock.view', 'supplier.manage', 'supplier.view_prices']);

const BEARING = {
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  category: 'Bearings',
  unit: 'pcs',
  standard_cost: '180.5',
  safety_stock: '30',
  reorder_level: null,
  is_active: true,
};
const SUPPLIER = { supplier_id: 5, name: 'Sahyadri Bearings', email: null, phone: null, is_active: true };
const OFFER = {
  supplier_id: 5,
  supplier_name: 'Sahyadri Bearings',
  supplier_is_active: true,
  material_id: 3,
  material_code: 'BRG-6205',
  material_name: 'Ball bearing 6205',
  material_is_active: true,
  unit: 'pcs',
  supplier_part_number: null,
  unit_price: '180',
  lead_time_days: 5,
  min_order_quantity: '50',
  pack_size: '10',
  is_active: true,
};
const page = (...items) => [200, { items, total: items.length, page: 1, page_size: 25 }];

const api = (user, changes) =>
  fakeApi({
    'POST /auth/refresh': session(user),
    'GET /materials': page(BEARING),
    'GET /materials/3': [200, BEARING],
    'GET /materials/3/suppliers': page(OFFER),
    'GET /materials/categories': [200, ['Bearings', 'Seals']],
    'GET /suppliers/5': [200, SUPPLIER],
    'GET /suppliers/5/materials': page(OFFER),
    ...changes,
  });
const bodyOf = (requests, name) => requests.find((request) => request.name === name)?.body;

const user = userEvent.setup();
const click = async (name) => user.click(await screen.findByRole('button', { name }));
const inDialog = async () => within(await screen.findByRole('dialog'));
const fill = async (input, text) => {
  await user.clear(input);
  await user.type(input, text);
};

afterEach(() => {
  cleanup();
  endSession();
});

describe('what each role sees', () => {
  test('a planner reads materials without costs, buttons or suppliers', async () => {
    const hidden = { ...BEARING, standard_cost: null };
    const requests = api(PLANNER, { 'GET /materials': page(hidden), 'GET /materials/3': [200, hidden] });
    openApp('/materials');
    await user.click(await screen.findByRole('link', { name: 'BRG-6205' }));
    await screen.findByRole('heading', { level: 1, name: 'BRG-6205' });

    expect(screen.queryByText(/cost/i)).not.toBeInTheDocument();
    for (const name of ['Edit', 'Deactivate']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    }
    expect(screen.queryByRole('link', { name: 'Suppliers' })).not.toBeInTheDocument();
    expect(requests.some(({ name }) => name.includes('suppliers'))).toBe(false);
  });

  test('an administrator edits suppliers but neither sees nor edits prices', async () => {
    api(ADMIN, { 'GET /suppliers/5/materials': page({ ...OFFER, unit_price: null }) });
    openApp('/suppliers/5');
    await screen.findByRole('link', { name: 'BRG-6205' });
    expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: 'Price' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add material' })).not.toBeInTheDocument();
  });
});

describe('materials', () => {
  test('a new one is checked, tidied and sent, and a taken code is shown beside its field', async () => {
    const requests = api(ADMIN, {
      'POST /materials': error(409, 'code_taken', 'x', {
        material_code: 'Another material already has this code.',
      }),
    });
    openApp('/materials');
    await click('Add material');
    const dialog = await inDialog();
    await fill(dialog.getByLabelText('Standard cost, ₹'), 'abc');
    await user.click(dialog.getByRole('button', { name: 'Add material' }));
    expect(await dialog.findByText('Enter a code')).toBeInTheDocument();
    expect(dialog.getByText('Enter an amount, such as 180.50')).toBeInTheDocument();
    expect(bodyOf(requests, 'POST /materials')).toBeUndefined();

    await fill(dialog.getByLabelText('Code'), ' cst-01 ');
    await fill(dialog.getByLabelText('Name'), 'Pump casing');
    await fill(dialog.getByLabelText('Category'), 'Castings');
    await fill(dialog.getByLabelText('Standard cost, ₹'), '1,450.50');
    await user.click(dialog.getByRole('button', { name: 'Add material' }));
    expect(await dialog.findByText('Another material already has this code.')).toBeInTheDocument();
    expect(bodyOf(requests, 'POST /materials')).toEqual({
      material_code: 'CST-01',
      material_name: 'Pump casing',
      category: 'Castings',
      unit: 'pcs',
      standard_cost: '1450.50',
      safety_stock: '0',
      reorder_level: null,
    });
  });

  test('an edit sends only what changed, even if someone else edits the record meanwhile', async () => {
    let current = BEARING;
    const requests = api(ADMIN, {
      'GET /materials/3': () => [200, current],
      'PATCH /materials/3': [200, BEARING],
    });
    openApp('/materials/3');
    await click('Edit');
    const dialog = await inDialog();
    await fill(dialog.getByLabelText('Reorder level'), '130');

    current = { ...BEARING, category: 'Rolling parts' };
    act(() => {
      focusManager.setFocused(false);
      focusManager.setFocused(true);
    });
    expect(await screen.findByText('Rolling parts')).toBeInTheDocument();
    expect(dialog.getByLabelText('Reorder level')).toHaveValue('130');

    await user.click(dialog.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(bodyOf(requests, 'PATCH /materials/3')).toEqual({ reorder_level: '130' });
  });
});

describe('what a supplier sells', () => {
  test('a material is found by code and sent by its ID', async () => {
    const requests = api(BUYER, { 'POST /suppliers/5/materials': [201, OFFER] });
    openApp('/suppliers/5');
    await click('Add material');
    const dialog = await inDialog();
    await user.click(dialog.getByRole('button', { name: 'Add material' }));
    expect(await dialog.findByText('Choose a material from the list')).toBeInTheDocument();

    await fill(dialog.getByLabelText('Material'), 'brg-6205');
    expect(await dialog.findByText('Ball bearing 6205', { selector: 'p' })).toBeInTheDocument();
    await fill(dialog.getByLabelText('Price, ₹ per piece'), '175.25');
    await fill(dialog.getByLabelText('Lead time, days'), '5');
    await user.click(dialog.getByRole('button', { name: 'Add material' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(bodyOf(requests, 'POST /suppliers/5/materials')).toEqual({
      material_id: 3,
      supplier_part_number: null,
      unit_price: '175.25',
      lead_time_days: 5,
      min_order_quantity: '1',
      pack_size: '1',
    });
  });

  test('deactivating asks first', async () => {
    const requests = api(BUYER, { 'POST /suppliers/5/materials/3/deactivate': [200, OFFER] });
    openApp('/suppliers/5');
    await click('Deactivate BRG-6205');
    const dialog = await inDialog();
    expect(requests.some(({ name }) => name.endsWith('/deactivate'))).toBe(false);
    await user.click(dialog.getByRole('button', { name: 'Deactivate' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(requests.some(({ name }) => name === 'POST /suppliers/5/materials/3/deactivate')).toBe(true);
  });
});
