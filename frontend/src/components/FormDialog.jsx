import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';

import Button from './Button.jsx';
import ErrorMessage from './ErrorMessage.jsx';
import Modal from './Modal.jsx';

/** Put each problem the API found next to its field, or above the form if it has none. */
function showApiError(error, setError, fieldNames) {
  const problems = Object.entries(error.fields ?? {}).filter(([name]) => fieldNames.includes(name));
  problems.forEach(([name, message], index) =>
    setError(name, { message }, { shouldFocus: index === 0 }),
  );
  if (problems.length === 0) setError('root', { message: error.message });
}

/**
 * A dialog with a form. The children are a function that receives `field`:
 *   {(field) => <FormField label="Name" {...field('name')} />}
 *
 * With onlyChanges, save receives just the fields that were edited, so two people who edit
 * different fields of one record do not undo each other's work.
 */
export default function FormDialog({
  title,
  confirm,
  schema,
  defaultValues,
  save,
  onlyChanges = false,
  onClose,
  children,
}) {
  const {
    register,
    handleSubmit,
    setError,
    setValue,
    formState: { errors, isSubmitting, dirtyFields },
  } = useForm({ resolver: zodResolver(schema), defaultValues });

  async function submit(values) {
    const sent = onlyChanges
      ? Object.fromEntries(Object.entries(values).filter(([name]) => dirtyFields[name]))
      : values;
    try {
      if (Object.keys(sent).length > 0) await save(sent);
      onClose();
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  const field = (name) => ({ error: errors[name], ...register(name) });

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-5">
        <ErrorMessage>{errors.root?.message}</ErrorMessage>
        {children(field, setValue)}
        <DialogButtons confirm={confirm} isBusy={isSubmitting} onClose={onClose} />
      </form>
    </Modal>
  );
}

export function DialogButtons({ confirm, isBusy, onClose }) {
  return (
    <div className="flex flex-wrap gap-3 pt-2">
      <Button type="submit" disabled={isBusy}>
        {confirm}
      </Button>
      <Button look="secondary" onClick={onClose}>
        Cancel
      </Button>
    </div>
  );
}
