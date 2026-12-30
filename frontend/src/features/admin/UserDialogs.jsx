import ActiveDialog from '../../components/ActiveDialog.jsx';
import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { useResetPassword, useSaveUser, useSetUserActive } from './hooks.js';
import { editUserSchema, newUserSchema, passwordSchema } from './schemas.js';

const PASSWORD_HINT = 'At least 12 characters. Tell them in person or by phone.';

/** Adds a user, or edits the one given. */
export function UserDialog({ user, roles, onClose }) {
  const change = useSaveUser(user?.user_id);
  const roleOptions = roles.map((role) => ({ value: role.role_id, label: role.role_name }));
  if (!user) roleOptions.unshift({ value: '', label: 'Choose a role' });

  return (
    <FormDialog
      title={user ? 'Edit user' : 'Add user'}
      confirm={user ? 'Save changes' : 'Add user'}
      schema={user ? editUserSchema : newUserSchema}
      defaultValues={
        user
          ? { name: user.name, email: user.email, role_id: user.role_id }
          : { name: '', email: '', role_id: '', password: '' }
      }
      save={change.mutateAsync}
      onlyChanges={Boolean(user)}
      onClose={onClose}
    >
      {(field) => (
        <>
          <FormField label="Name" autoComplete="off" {...field('name')} />
          <FormField label="Email" type="email" autoComplete="off" {...field('email')} />
          <FormField label="Role" options={roleOptions} {...field('role_id')} />
          {!user && (
            <FormField
              label="First password"
              type="password"
              autoComplete="new-password"
              hint={PASSWORD_HINT}
              {...field('password')}
            />
          )}
        </>
      )}
    </FormDialog>
  );
}

export function PasswordDialog({ user, onClose }) {
  const change = useResetPassword(user.user_id);

  return (
    <FormDialog
      title="Reset password"
      confirm="Reset password"
      schema={passwordSchema}
      defaultValues={{ password: '' }}
      save={change.mutateAsync}
      onClose={onClose}
    >
      {(field) => (
        <>
          <p>{user.name} will be signed out everywhere and must use the new password.</p>
          <FormField
            label="New password"
            type="password"
            autoComplete="new-password"
            hint={PASSWORD_HINT}
            {...field('password')}
          />
        </>
      )}
    </FormDialog>
  );
}

export function UserActiveDialog({ user, onClose }) {
  return (
    <ActiveDialog
      name={user.name}
      isActive={user.is_active}
      effect={
        user.is_active
          ? 'They will be signed out everywhere and cannot sign in again. Their history stays.'
          : 'They can sign in again with their current password.'
      }
      change={useSetUserActive(user.user_id)}
      onClose={onClose}
    />
  );
}
