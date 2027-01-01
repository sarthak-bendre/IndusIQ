import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from './api/client.js';
import { ADMIN, error, fakeApi, openApp, session, VIEWER } from './test/fakeApi.js';

const SIGNED_OUT = error(401, 'not_signed_in');
const ROLES = [
  { role_id: 1, role_name: 'Administrator', permissions: ['system.manage', 'audit.view'] },
  { role_id: 7, role_name: 'Management Viewer', permissions: ['spend.view'] },
];
const KETAN = { ...VIEWER, role_id: 7, is_active: true, created_at: '2026-12-30T06:00:00Z' };
const MEERA = { ...ADMIN, role_id: 1, is_active: true, created_at: '2026-12-30T06:00:00Z' };
const page = (items) => [200, { items, total: items.length, page: 1, page_size: 25 }];
const adminApi = {
  'POST /auth/refresh': session(ADMIN),
  'GET /auth/me': [200, ADMIN],
  'GET /users': page([KETAN, MEERA]),
  'GET /roles': [200, ROLES],
  'GET /permissions': [
    200,
    [
      { code: 'system.manage', description: 'Manage users, roles and settings' },
      { code: 'spend.view', description: 'View spend and stock valuation' },
      { code: 'audit.view', description: 'View the audit log' },
    ],
  ],
};

const user = userEvent.setup();
const title = (name) => screen.findByRole('heading', { level: 1, name });
const click = async (name) => user.click(await screen.findByRole('button', { name }));

afterEach(() => {
  cleanup();
  endSession();
});

async function signIn(password = 'correct horse battery') {
  await title('Sign in');
  await user.type(screen.getByLabelText('Email'), 'ketan@example.com');
  await user.type(screen.getByLabelText('Password'), password);
  await click('Sign in');
}

describe('signing in', () => {
  test('is needed first, then opens the page that was asked for', async () => {
    fakeApi({ ...adminApi, 'POST /auth/refresh': SIGNED_OUT, 'POST /auth/login': session(ADMIN) });
    openApp('/admin/users');
    await signIn();
    await title('Users');
  });

  test('explains a refusal and clears only the password', async () => {
    fakeApi({
      'POST /auth/refresh': SIGNED_OUT,
      'POST /auth/login': error(401, 'wrong_credentials', 'The email or password is not correct.'),
    });
    openApp('/login');
    await signIn('wrong');
    expect(await screen.findByText('The email or password is not correct.')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toHaveValue('');
    expect(screen.getByLabelText('Email')).toHaveValue('ketan@example.com');
  });

  test('puts the drawn pump together while the form is filled in', async () => {
    fakeApi({ 'POST /auth/refresh': SIGNED_OUT });
    openApp('/login');
    expect(await screen.findByText('Bearing short')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Email'), 'ketan@example.com');
    expect(screen.getByText('Bearing ordered')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Password'), 'x');
    expect(screen.getByText('Ready to build')).toBeInTheDocument();
    await user.clear(screen.getByLabelText('Password'));
    expect(screen.getByText('Bearing ordered')).toBeInTheDocument();
  });

  test('continues an earlier session after a page reload', async () => {
    fakeApi({ 'POST /auth/refresh': session(VIEWER) });
    openApp('/');
    await title('Dashboard');
  });

  test('shows on every page whose figures these are', async () => {
    fakeApi({
      'POST /auth/refresh': session(VIEWER),
      'GET /settings/company': [200, { company_name: 'Torna Pumps (demo)' }],
    });
    openApp('/account');
    expect(await screen.findByText('Torna Pumps (demo)')).toBeInTheDocument();
  });
});

describe('signing out', () => {
  test('returns to the login page, and the next person starts at the dashboard', async () => {
    fakeApi({
      'POST /auth/refresh': session(VIEWER),
      'POST /auth/logout': [204],
      'POST /auth/login': session(ADMIN),
    });
    openApp('/account');
    await click('Sign out');
    await signIn();
    await title('Dashboard');
  });

  test('says so when it did not work, because the session is still open', async () => {
    fakeApi({ 'POST /auth/refresh': session(VIEWER), 'POST /auth/logout': [502, ''] });
    openApp('/account');
    await click('Sign out');
    expect(await screen.findByText(/You are still signed in/)).toBeInTheDocument();
    await title('Ketan Deshpande');
  });
});

test('a role without the permission sees no menu entry and no page, and sends no request for it', async () => {
  const requests = fakeApi({ 'POST /auth/refresh': session(VIEWER) });
  openApp('/admin/users');
  await title('Your role cannot open this page');
  expect(screen.queryByRole('link', { name: 'Administration' })).not.toBeInTheDocument();
  await waitFor(() =>
    expect(requests.map(({ name }) => name)).toEqual(['POST /auth/refresh', 'GET /settings/company']),
  );
});

describe('users', () => {
  test('cannot be deactivated from your own row', async () => {
    fakeApi(adminApi);
    openApp('/admin');
    await screen.findByRole('button', { name: 'Deactivate Ketan Deshpande' });
    expect(screen.queryByRole('button', { name: 'Deactivate Meera Kulkarni' })).not.toBeInTheDocument();
  });

  test('are checked before sending, then show the problem the API found beside its field', async () => {
    const requests = fakeApi({
      ...adminApi,
      'POST /users': error(409, 'email_taken', 'x', { email: 'Another user already has this email.' }),
    });
    openApp('/admin/users');
    await click('Add user');
    const dialog = within(screen.getByRole('dialog', { name: 'Add user' }));

    await user.type(dialog.getByLabelText('Name'), 'Ketan');
    await user.type(dialog.getByLabelText('First password'), 'short');
    await user.click(dialog.getByRole('button', { name: 'Add user' }));
    expect(await dialog.findByText('Use at least 12 characters')).toBeInTheDocument();
    expect(dialog.getByLabelText('Role')).toBeInvalid();
    expect(requests.some(({ name }) => name === 'POST /users')).toBe(false);

    await user.type(dialog.getByLabelText('First password'), ' but now long enough');
    await user.type(dialog.getByLabelText('Email'), 'ketan@example.com');
    await user.selectOptions(dialog.getByLabelText('Role'), 'Management Viewer');
    await user.click(dialog.getByRole('button', { name: 'Add user' }));
    expect(await dialog.findByText('Another user already has this email.')).toBeInTheDocument();
    expect(dialog.getByLabelText('Email')).toBeInvalid();
    expect(dialog.getByLabelText('Email')).toHaveFocus();
    expect(requests.find(({ name }) => name === 'POST /users').body).toEqual({
      name: 'Ketan',
      email: 'ketan@example.com',
      role_id: 7,
      password: 'short but now long enough',
    });
  });

  test('are deactivated only after confirming', async () => {
    const requests = fakeApi({
      ...adminApi,
      'POST /users/2/deactivate': [200, { ...KETAN, is_active: false }],
    });
    openApp('/admin/users');
    await click('Deactivate Ketan Deshpande');
    expect(requests.some(({ name }) => name.endsWith('deactivate'))).toBe(false);
    await click('Deactivate');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(requests.some(({ name }) => name === 'POST /users/2/deactivate')).toBe(true);
  });

  test('are searched through the URL, starting again at page one', async () => {
    const requests = fakeApi(adminApi);
    openApp('/admin/users?page=3&is_active=true');
    await user.type(await screen.findByLabelText('Search name or email'), 'kar');
    await waitFor(() =>
      expect(requests.at(-1)).toMatchObject({
        name: 'GET /users',
        params: { search: 'kar', is_active: 'true' },
      }),
    );
    expect(requests.at(-1).params.page).toBeUndefined();
  });
});

test('saving a role sends its complete new list', async () => {
  const requests = fakeApi({
    ...adminApi,
    'PUT /roles/7/permissions': [200, { ...ROLES[1], permissions: ['spend.view', 'audit.view'] }],
  });
  openApp('/admin/roles?role=7');
  const save = await screen.findByRole('button', { name: 'Save changes' });
  expect(save).toBeDisabled();
  await user.click(screen.getByLabelText('View the audit log'));
  await user.click(save);
  await waitFor(() =>
    expect(requests.find(({ name }) => name.startsWith('PUT'))?.body).toEqual({
      permissions: ['spend.view', 'audit.view'],
    }),
  );
});
