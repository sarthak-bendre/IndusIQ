import ErrorMessage from './ErrorMessage.jsx';
import { DialogButtons } from './FormDialog.jsx';
import Modal from './Modal.jsx';

/** Asks before doing something. change: the mutation, run with `value` when confirmed. */
export default function ConfirmDialog({ title, confirm, change, value, onClose, children }) {
  function submit(event) {
    event.preventDefault();
    change.mutate(value, { onSuccess: onClose });
  }

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} className="space-y-5">
        {children}
        <ErrorMessage>{change.error?.message}</ErrorMessage>
        <DialogButtons confirm={confirm} isBusy={change.isPending} onClose={onClose} />
      </form>
    </Modal>
  );
}
