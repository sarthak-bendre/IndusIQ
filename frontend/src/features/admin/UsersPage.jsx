import { useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, StatusFilter } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import RowActions from '../../components/RowActions.jsx';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { useRoles, useUsers } from './hooks.js';
import { PasswordDialog, UserActiveDialog, UserDialog } from './UserDialogs.jsx';

const DIALOGS = { edit: UserDialog, password: PasswordDialog, active: UserActiveDialog };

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
    { header: 'Status', render: (user) => <ActiveBadge isActive={user.is_active} /> },
    {
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (user) => (
        <RowActions
          name={user.name}
          actions={{
            Edit: () => open('edit', user),
            'Reset password': () => open('password', user),
            ...(user.user_id !== me.user_id && {
              [user.is_active ? 'Deactivate' : 'Activate']: () => open('active', user),
            }),
          }}
        />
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
        <SearchBox
          label="Search name or email"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField
          label="Role"
          value={filters.role_id ?? ''}
          onChange={(event) => setFilters({ role_id: event.target.value })}
          options={[
            { value: '', label: 'All roles' },
            ...roles.map((role) => ({ value: role.role_id, label: role.role_name })),
          ]}
        />
        <StatusFilter
          value={filters.is_active}
          onChange={(value) => setFilters({ is_active: value })}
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
