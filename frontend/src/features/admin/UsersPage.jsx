import { useEffect, useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import FormField from '../../components/FormField.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { useRoles, useUsers } from './hooks.js';
import { ActiveDialog, PasswordDialog, UserDialog } from './UserDialogs.jsx';

const DIALOGS = { edit: UserDialog, password: PasswordDialog, active: ActiveDialog };

function SearchBox({ value, onSearch }) {
  const [text, setText] = useState(value);

  // Search shortly after typing stops, not on every key.
  useEffect(() => {
    if (text === value) return undefined;
    const timer = setTimeout(() => onSearch(text), 300);
    return () => clearTimeout(timer);
  });

  return (
    <FormField
      label="Search name or email"
      type="search"
      maxLength={120}
      value={text}
      onChange={(event) => setText(event.target.value)}
    />
  );
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const [dialog, setDialog] = useState(null);
  const users = useUsers(filters);
  const { data: roles = [] } = useRoles();

  const open = (name, user) => setDialog({ name, user });
  const Dialog = dialog && DIALOGS[dialog.name];

  const columns = [
    {
      header: 'Name and email',
      render: (user) => (
        <>
          <p className="font-semibold">{user.name}</p>
          <p className="text-ink-soft">{user.email}</p>
        </>
      ),
    },
    { header: 'Role', render: (user) => user.role_name, className: 'whitespace-nowrap' },
    {
      header: 'Status',
      render: (user) =>
        user.is_active ? (
          <StatusBadge tone="good">Active</StatusBadge>
        ) : (
          <StatusBadge tone="unknown">Deactivated</StatusBadge>
        ),
    },
    {
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (user) => (
        <div className="flex gap-5">
          <RowButton user={user} onClick={() => open('edit', user)}>
            Edit
          </RowButton>
          <RowButton user={user} onClick={() => open('password', user)}>
            Reset password
          </RowButton>
          {user.user_id !== me.user_id && (
            <RowButton user={user} onClick={() => open('active', user)}>
              {user.is_active ? 'Deactivate' : 'Activate'}
            </RowButton>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Users</h1>
        <Button onClick={() => open('edit')}>Add user</Button>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
        <SearchBox value={filters.search ?? ''} onSearch={(search) => setFilters({ search })} />
        <FormField
          label="Role"
          value={filters.role_id ?? ''}
          onChange={(event) => setFilters({ role_id: event.target.value })}
          options={[
            { value: '', label: 'All roles' },
            ...roles.map((role) => ({ value: role.role_id, label: role.role_name })),
          ]}
        />
        <FormField
          label="Status"
          value={filters.is_active ?? ''}
          onChange={(event) => setFilters({ is_active: event.target.value })}
          options={[
            { value: '', label: 'All' },
            { value: 'true', label: 'Active' },
            { value: 'false', label: 'Deactivated' },
          ]}
        />
      </div>
      <DataTable
        label="Users"
        columns={columns}
        query={users}
        rowKey={(user) => user.user_id}
        emptyText="No users match these filters."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {Dialog && <Dialog user={dialog.user} roles={roles} onClose={() => setDialog(null)} />}
    </>
  );
}

/** Its spoken name includes the user, because "Edit" alone repeats on every row. */
function RowButton({ user, children, onClick }) {
  return (
    <Button look="text" onClick={onClick} aria-label={`${children} ${user.name}`}>
      {children}
    </Button>
  );
}
