import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useAdd, useRecord } from '../../lib/records.js';
import { CAN_SEE_VALUE } from './access.js';
import Approvals from './Approvals.jsx';
import { ApproveDialog, RejectDialog, SubmitDialog } from './dialogs.jsx';
import Quotations from './Quotations.jsx';
import RequisitionStatus from './RequisitionStatus.jsx';

export default function RequisitionPage() {
  const { requisitionId } = useParams();
  const { can } = useAuth();
  const path = `/procurement/requisitions/${requisitionId}`;
  const { data: requisition, error } = useRecord(path);
  const seesValue = can(...CAN_SEE_VALUE);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!requisition) return <p role="status">Loading</p>;

  const value = requisition.total_value === null ? 'A price is missing' : formatMoney(requisition.total_value);

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="wide-heading text-3xl md:text-4xl">{requisition.number}</h1>
          <p className="mt-1 max-w-prose text-lg">{requisition.justification}</p>
          <div className="mt-3">
            <RequisitionStatus requisition={requisition} />
          </div>
        </div>
        <Actions requisition={requisition} path={path} />
      </div>
      <div className="grid gap-10 lg:grid-cols-2">
        <DetailList
          details={[
            ['Raised by', requisition.requested_by_name],
            ['Raised on', formatDateTime(requisition.created_at)],
            ['Needed by', requisition.needed_by && formatDate(requisition.needed_by)],
            ['Estimated value', seesValue ? value : null],
          ]}
        />
        <Approvals requisition={requisition} />
      </div>
      <section>
        <h2 className="wide-heading mb-4 text-2xl">Materials</h2>
        <Table
          label="Materials"
          columns={seesValue ? [...COLUMNS, ...PRICES] : COLUMNS}
          rows={requisition.items}
          rowKey={(item) => item.req_item_id}
        />
      </section>
      <Quotations requisition={requisition} path={path} seesValue={seesValue} />
    </div>
  );
}

const COLUMNS = [
  {
    header: 'Material',
    render: (item) => (
      <>
        <Link to={`/materials/${item.material_id}`} className="text-link">
          {item.material_code}
        </Link>
        <p className="mt-0.5">{item.material_name}</p>
      </>
    ),
  },
  { header: 'Supplier', render: (item) => item.preferred_supplier_name ?? 'Not chosen' },
  { header: 'Quantity', isNumber: true, render: (item) => formatQuantity(item.quantity, item.unit) },
];
const PRICES = [
  {
    header: 'Estimated price',
    isNumber: true,
    render: ({ estimated_unit_price: price, unit }) =>
      price === null ? 'Missing' : `${formatMoney(price)} per ${oneUnit(unit)}`,
  },
  { header: 'Value', isNumber: true, render: ({ value }) => value !== null && formatMoney(value) },
];

function Actions({ requisition, path }) {
  const navigate = useNavigate();
  const [dialog, setDialog] = useState(null);
  const revise = useAdd(`${path}/revise`);
  const close = () => setDialog(null);
  // Keeps the version that was on screen, so nobody approves something they have not seen.
  const open = (Dialog) => setDialog({ Dialog, requisition });
  const may = (action) => requisition.actions.includes(action);

  return (
    <div className="max-w-xs space-y-3 md:text-right">
      <div className="flex flex-wrap gap-3 md:justify-end">
        {may('edit') && (
          <>
            <Button onClick={() => open(SubmitDialog)}>Submit</Button>
            <Button look="secondary" onClick={() => navigate('edit')}>
              Edit
            </Button>
          </>
        )}
        {may('decide') && (
          <>
            <Button onClick={() => open(ApproveDialog)}>Approve</Button>
            <Button look="secondary" onClick={() => open(RejectDialog)}>
              Reject
            </Button>
          </>
        )}
        {may('revise') && (
          <Button disabled={revise.isPending} onClick={() => revise.mutate()}>
            Revise
          </Button>
        )}
      </div>
      {requisition.blocked_reason && <p className="text-ink-soft">{requisition.blocked_reason}</p>}
      <ErrorMessage>{revise.error?.message}</ErrorMessage>
      {dialog && <dialog.Dialog requisition={dialog.requisition} path={path} onClose={close} />}
    </div>
  );
}
