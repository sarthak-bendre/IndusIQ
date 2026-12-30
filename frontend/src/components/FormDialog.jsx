import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';

import { showApiError } from '../lib/showApiError.js';
import Button from './Button.jsx';
import ErrorMessage from './ErrorMessage.jsx';
import Modal from './Modal.jsx';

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
  dismiss,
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
        <DialogButtons confirm={confirm} dismiss={dismiss} isBusy={isSubmitting} onClose={onClose} />
      </form>
    </Modal>
  );
}

export function DialogButtons({ confirm, dismiss = 'Cancel', isBusy, onClose }) {
  return (
    <div className="flex flex-wrap gap-3 pt-2">
      <Button type="submit" disabled={isBusy}>
        {confirm}
      </Button>
      <Button look="secondary" onClick={onClose}>
        {dismiss}
      </Button>
    </div>
  );
}
