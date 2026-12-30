import ConfirmDialog from './ConfirmDialog.jsx';

/**
 * Asks before deactivating a record, and before activating it again.
 * change: a mutation that takes the new state. effect: what will happen, in one sentence.
 */
export default function ActiveDialog({ name, isActive, effect, change, onClose }) {
  const action = isActive ? 'Deactivate' : 'Activate';

  return (
    <ConfirmDialog
      title={`${action} ${name}?`}
      confirm={action}
      change={change}
      value={!isActive}
      onClose={onClose}
    >
      <p>{effect}</p>
    </ConfirmDialog>
  );
}
