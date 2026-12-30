import ErrorMessage from './ErrorMessage.jsx';
import { DialogButtons } from './FormDialog.jsx';
import Modal from './Modal.jsx';

/**
 * Asks before deactivating a record, and before activating it again.
 * change: a mutation that takes the new state. effect: what will happen, in one sentence.
 */
export default function ActiveDialog({ name, isActive, effect, change, onClose }) {
  const action = isActive ? 'Deactivate' : 'Activate';

  function confirm(event) {
    event.preventDefault();
    change.mutate(!isActive, { onSuccess: onClose });
  }

  return (
    <Modal title={`${action} ${name}?`} onClose={onClose}>
      <form onSubmit={confirm} className="space-y-5">
        <p>{effect}</p>
        <ErrorMessage>{change.error?.message}</ErrorMessage>
        <DialogButtons confirm={action} isBusy={change.isPending} onClose={onClose} />
      </form>
    </Modal>
  );
}
