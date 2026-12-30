import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import ReasonDialog from '../../components/ReasonDialog.jsx';
import { formatDate, formatQuantity } from '../../lib/format.js';
import { useAdd } from '../../lib/records.js';

export function ConfirmPlanDialog({ plan, path, onClose }) {
  const confirm = useAdd(`${path}/confirm`);
  return (
    <ConfirmDialog
      title={`Confirm ${plan.number}?`}
      confirm="Confirm plan"
      change={confirm}
      value={{ version: plan.version }}
      onClose={onClose}
    >
      <p>
        This fixes what the plan needs, from the BOM that applies on {formatDate(plan.start_date)}. After
        this, the plan cannot be changed, only cancelled.
      </p>
      <p>What is short then appears on the Shortages page, where procurement sees it.</p>
    </ConfirmDialog>
  );
}

export function ReserveDialog({ plan, path, onClose }) {
  const reserve = useAdd(`${path}/reserve`);
  return (
    <ConfirmDialog
      title={`Reserve stock for ${plan.number}?`}
      confirm="Reserve stock"
      change={reserve}
      onClose={onClose}
    >
      <p>
        IndusIQ holds as much as this plan needs and the warehouses have. Until you release it, nobody can
        use it for anything else.
      </p>
      <p>If something is short, reserve again when it has arrived.</p>
    </ConfirmDialog>
  );
}

export function ReleaseDialog({ plan, path, onClose }) {
  const release = useAdd(`${path}/release`);
  return (
    <ConfirmDialog
      title={`Release the stock of ${plan.number}?`}
      confirm="Release stock"
      change={release}
      onClose={onClose}
    >
      <p>Other plans can then use it:</p>
      <Reserved plan={plan} />
    </ConfirmDialog>
  );
}

export function StartDialog({ plan, path, onClose }) {
  const start = useAdd(`${path}/start`);
  return (
    <ConfirmDialog title={`Start ${plan.number}?`} confirm="Start production" change={start} onClose={onClose}>
      <p>Everything it needs is reserved. The storekeeper can then issue the materials to production.</p>
    </ConfirmDialog>
  );
}

export function CompleteDialog({ plan, path, onClose }) {
  const complete = useAdd(`${path}/complete`);
  return (
    <ConfirmDialog
      title={`Complete ${plan.number}?`}
      confirm="Complete plan"
      change={complete}
      onClose={onClose}
    >
      <p>
        All {formatQuantity(plan.planned_quantity, 'pcs')} of {plan.product_name} are made.
      </p>
      {hasReserved(plan) && (
        <>
          <p>This is still reserved and was never issued. It becomes free for others:</p>
          <Reserved plan={plan} />
        </>
      )}
    </ConfirmDialog>
  );
}

export function CancelPlanDialog({ plan, path, onClose }) {
  const cancel = useAdd(`${path}/cancel`);
  return (
    <ReasonDialog
      title={`Cancel ${plan.number}?`}
      confirm="Cancel plan"
      change={cancel}
      isOptional={plan.status === 'draft'}
      onClose={onClose}
    >
      {hasReserved(plan) && <p>The stock it holds becomes free for others.</p>}
      {plan.materials.some((item) => Number(item.issued_quantity) > 0) && (
        <p>
          Materials that were issued stay issued. If some come back, the storekeeper records them with Receive
          stock.
        </p>
      )}
    </ReasonDialog>
  );
}

const hasReserved = (plan) => plan.materials.some((item) => Number(item.reserved_quantity) > 0);

function Reserved({ plan }) {
  return (
    <ul className="max-h-60 overflow-y-auto">
      {plan.materials
        .filter((item) => Number(item.reserved_quantity) > 0)
        .map((item) => (
          <li key={item.material_id} className="font-medium">
            {item.material_code}, {formatQuantity(item.reserved_quantity, item.unit)}
          </li>
        ))}
    </ul>
  );
}
