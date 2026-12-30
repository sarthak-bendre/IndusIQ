import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import Modal from '../../components/Modal.jsx';
import { useResetPassword, useSaveUser, useSetUserActive } from './hooks.js';
import { editUserSchema, newUserSchema, passwordSchema } from './schemas.js';

const PASSWORD_HINT = 'At least 12 characters. Tell them in person or by phone.';

/** Put each problem the API found next to its field, or above the form if it has none. */
function showApiError(error, setError, fieldNames) {
  const problems = Object.entries(error.fields ?? {}).filter(([name]) => fieldNames.includes(name));
  problems.forEach(([name, message], index) =>
    setError(name, { message }, { shouldFocus: index === 0 }),
  );
  if (problems.length === 0) setError('root', { message: error.message });
}

function useDialogForm({ schema, defaultValues, change, onClose }) {
  const form = useForm({ resolver: zodResolver(schema), defaultValues });
  const submit = form.handleSubmit(async (values) => {
    try {
      await change.mutateAsync(values);
      onClose();
    } catch (error) {
      showApiError(error, form.setError, Object.keys(defaultValues));
    }
  });
  return { ...form, submit };
}

function DialogButtons({ confirm, cancel = 'Cancel', isBusy, onClose, ...props }) {
  return (
    <div className="flex flex-wrap gap-3 pt-2">
      <Button type="submit" disabled={isBusy} {...props}>
        {confirm}
      </Button>
      <Button look="secondary" onClick={onClose}>
        {cancel}
      </Button>
    </div>
  );
}

/** Adds a user, or edits the one given. */
export function UserDialog({ user, roles, onClose }) {
  const change = useSaveUser(user?.user_id);
  const {
    register,
    submit,
    formState: { errors, isSubmitting },
  } = useDialogForm({
    schema: user ? editUserSchema : newUserSchema,
    defaultValues: user
      ? { name: user.name, email: user.email, role_id: user.role_id }
      : { name: '', email: '', role_id: '', password: '' },
    change,
    onClose,
  });
  const roleOptions = roles.map((role) => ({ value: role.role_id, label: role.role_name }));
  if (!user) roleOptions.unshift({ value: '', label: 'Choose a role' });

  return (
    <Modal title={user ? 'Edit user' : 'Add user'} onClose={onClose}>
      <form onSubmit={submit} noValidate className="space-y-5">
        <ErrorMessage>{errors.root?.message}</ErrorMessage>
        <FormField label="Name" autoComplete="off" error={errors.name} {...register('name')} />
        <FormField
          label="Email"
          type="email"
          autoComplete="off"
          error={errors.email}
          {...register('email')}
        />
        <FormField label="Role" options={roleOptions} error={errors.role_id} {...register('role_id')} />
        {!user && (
          <FormField
            label="First password"
            type="password"
            autoComplete="new-password"
            hint={PASSWORD_HINT}
            error={errors.password}
            {...register('password')}
          />
        )}
        <DialogButtons
          confirm={user ? 'Save changes' : 'Add user'}
          isBusy={isSubmitting}
          onClose={onClose}
        />
      </form>
    </Modal>
  );
}

export function PasswordDialog({ user, onClose }) {
  const {
    register,
    submit,
    formState: { errors, isSubmitting },
  } = useDialogForm({
    schema: passwordSchema,
    defaultValues: { password: '' },
    change: useResetPassword(user.user_id),
    onClose,
  });

  return (
    <Modal title="Reset password" onClose={onClose}>
      <form onSubmit={submit} noValidate className="space-y-5">
        <p>{user.name} will be signed out everywhere and must use the new password.</p>
        <ErrorMessage>{errors.root?.message}</ErrorMessage>
        <FormField
          label="New password"
          type="password"
          autoComplete="new-password"
          hint={PASSWORD_HINT}
          error={errors.password}
          {...register('password')}
        />
        <DialogButtons confirm="Reset password" isBusy={isSubmitting} onClose={onClose} />
      </form>
    </Modal>
  );
}

/** Asks before deactivating, and before activating again. */
export function ActiveDialog({ user, onClose }) {
  const change = useSetUserActive();
  const action = user.is_active ? 'Deactivate' : 'Activate';

  function confirm(event) {
    event.preventDefault();
    change.mutate({ userId: user.user_id, isActive: !user.is_active }, { onSuccess: onClose });
  }

  return (
    <Modal title={`${action} ${user.name}?`} onClose={onClose}>
      <form onSubmit={confirm} className="space-y-5">
        <p>
          {user.is_active
            ? 'They will be signed out everywhere and cannot sign in again. Their history stays.'
            : 'They can sign in again with their current password.'}
        </p>
        <ErrorMessage>{change.error?.message}</ErrorMessage>
        <DialogButtons confirm={action} isBusy={change.isPending} onClose={onClose} />
      </form>
    </Modal>
  );
}
