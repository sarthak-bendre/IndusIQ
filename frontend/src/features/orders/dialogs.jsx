import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import ReasonDialog from '../../components/ReasonDialog.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useAdd } from '../../lib/records.js';

export function SendDialog({ order, path, onClose }) {
  const send = useAdd(`${path}/send`);
  return (
    <ConfirmDialog
      title={`Mark ${order.number} as sent?`}
      confirm="Mark as sent"
      change={send}
      value={{ version: order.version }}
      onClose={onClose}
    >
      <p>
        IndusIQ does not send it for you. Print it or save it as a PDF, and send it to{' '}
        {order.supplier_name} yourself.
      </p>
      <p>After this, the order cannot be changed and deliveries can be recorded.</p>
    </ConfirmDialog>
  );
}

export function CancelDialog({ order, path, onClose }) {
  const cancel = useAdd(`${path}/cancel`);
  const isDraft = order.status === 'draft';
  return (
    <ReasonDialog
      title={`Cancel ${order.number}?`}
      confirm="Cancel order"
      change={cancel}
      isOptional={isDraft}
      onClose={onClose}
    >
      {!isDraft && <p>Tell {order.supplier_name} yourself. IndusIQ does not.</p>}
      <p>What was on it can be ordered again.</p>
    </ReasonDialog>
  );
}

export function CloseDialog({ order, path, onClose }) {
  const close = useAdd(`${path}/close`);
  const due = order.items.filter((item) => Number(item.due_quantity) > 0);
  return (
    <ReasonDialog
      title={`Close ${order.number}?`}
      confirm="Close order"
      change={close}
      isOptional={due.length === 0}
      onClose={onClose}
    >
      {due.length === 0 ? (
        <p>Everything has arrived.</p>
      ) : (
        <>
          <p>No more deliveries can be recorded for it. This has not arrived, and can be ordered again:</p>
          <ul>
            {due.map((item) => (
              <li key={item.po_item_id} className="font-medium">
                {item.material_code}, {formatQuantity(item.due_quantity, item.unit)}
              </li>
            ))}
          </ul>
        </>
      )}
    </ReasonDialog>
  );
}
