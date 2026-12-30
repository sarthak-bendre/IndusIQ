import { useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { usePermissions, useRoles, useSetRolePermissions } from './hooks.js';

export default function RolesPage() {
  const roles = useRoles();
  const permissions = usePermissions();
  const [filters, setFilters] = useUrlFilters();
  const error = roles.error ?? permissions.error;

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!roles.data || !permissions.data) return <p role="status">Loading</p>;

  const role = roles.data.find(({ role_id: id }) => String(id) === filters.role) ?? roles.data[0];

  return (
    <div className="max-w-2xl">
      <h1 className="wide-heading text-3xl md:text-4xl">Roles</h1>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        Choose what each role may do. A change applies at once to everyone with that role.
      </p>
      <FormField
        label="Role"
        value={role.role_id}
        onChange={(event) => setFilters({ role: event.target.value })}
        options={roles.data.map(({ role_id: value, role_name: label }) => ({ value, label }))}
      />
      {/* The key starts a fresh form for each role and after each save. */}
      <PermissionForm
        key={`${role.role_id} ${role.permissions}`}
        role={role}
        permissions={permissions.data}
      />
    </div>
  );
}

function PermissionForm({ role, permissions }) {
  const { reloadUser } = useAuth();
  const [chosen, setChosen] = useState(role.permissions);
  const save = useSetRolePermissions(role.role_id);
  const isChanged =
    chosen.length !== role.permissions.length || chosen.some((code) => !role.permissions.includes(code));

  function toggle(code) {
    setChosen(chosen.includes(code) ? chosen.filter((other) => other !== code) : [...chosen, code]);
  }

  function submit(event) {
    event.preventDefault();
    // It may be my own role, so the menu may need to change too.
    save.mutate(chosen, { onSettled: () => reloadUser().catch(() => {}) });
  }

  return (
    <form onSubmit={submit} className="mt-6">
      <fieldset>
        <legend className="mb-2 font-medium">{role.role_name} may</legend>
        <div className="divide-y divide-steel bg-white">
          {permissions.map(({ code, description }) => (
            <label key={code} className="flex cursor-pointer items-center gap-3 px-4 py-2.5">
              <input
                type="checkbox"
                checked={chosen.includes(code)}
                onChange={() => toggle(code)}
                className="size-4.5 accent-layout"
              />
              {description}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="mt-5 space-y-5">
        <ErrorMessage>{save.error?.message}</ErrorMessage>
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={!isChanged || save.isPending}>
            Save changes
          </Button>
          {isChanged && (
            <Button look="secondary" onClick={() => setChosen(role.permissions)}>
              Undo changes
            </Button>
          )}
        </div>
      </div>
    </form>
  );
}
