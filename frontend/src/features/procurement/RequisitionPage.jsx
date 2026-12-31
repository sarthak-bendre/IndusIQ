import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useAdd, useList, useRecord } from '../../lib/records.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { OrderStatus } from '../orders/OrderStatus.jsx';
import { CAN_SEE_VALUE } from './access.js';
import Approvals from './Approvals.jsx';
import { ApproveDialog, RejectDialog, ReviseDialog, SubmitDialog } from './dialogs.jsx';
import Quotations from './Quotations.jsx';
import RequisitionStatus, { isApproved } from './RequisitionStatus.jsx';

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
          columns={[...COLUMNS, ...(isApproved(requisition) ? [REMAINING] : []), ...(seesValue ? PRICES : [])]}
          rows={requisition.items}
          rowKey={(item) => item.req_item_id}
        />
      </section>
      <Orders requisitionId={requisition.requisition_id} />
      <Quotations requisition={requisition} path={path} seesValue={seesValue} />
    </div>
  );
}

const COLUMNS = [
  { header: 'Material', render: (item) => <MaterialName item={item} /> },
  { header: 'Supplier', render: (item) => item.preferred_supplier_name ?? 'Not chosen' },
  { header: 'Quantity', isNumber: true, render: (item) => formatQuantity(item.quantity, item.unit) },
];
const REMAINING = {
  header: 'Still to order',
  isNumber: true,
  render: (item) => formatQuantity(item.remaining_quantity, item.unit),
};
const PRICES = [
  {
    header: 'Estimated price',
    isNumber: true,
    render: ({ estimated_unit_price: price, unit, ...item }) => (
      <>
        <p>{price === null ? 'Missing' : `${formatMoney(price)} per ${oneUnit(unit)}`}</p>
        <LastPrice item={item} />
      </>
    ),
  },
  { header: 'Value', isNumber: true, render: ({ value }) => value !== null && formatMoney(value) },
];

/** What the same material cost the last time, for whoever approves the new price. */
function LastPrice({ item: { last_order: last, price_increase_percent: percent, is_price_increase: isMore } }) {
  if (!last) return null;
  return (
    <div className="mt-1 text-sm">
      {isMore && <StatusBadge tone="waiting">{Number(percent)}% more than the last time</StatusBadge>}
      <p className="text-ink-soft">
        Last order {formatMoney(last.unit_price)}, {formatDate(last.sent_at)},{' '}
        <Link to={`/procurement/orders/${last.po_id}`} className="text-link">
          {last.number}
        </Link>
      </p>
    </div>
  );
}

function Orders({ requisitionId }) {
  const { data } = useList('/procurement/purchase-orders', { requisition_id: requisitionId, page_size: 100 });
  if (!data?.total) return null;
  return (
    <section>
      <h2 className="wide-heading mb-4 text-2xl">Orders</h2>
      <Table label="Orders" columns={ORDER_COLUMNS} rows={data.items} rowKey={(order) => order.po_id} />
    </section>
  );
}

const ORDER_COLUMNS = [
  {
    header: 'Order',
    render: (order) => (
      <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
        {order.number}
      </Link>
    ),
  },
  { header: 'Supplier', render: (order) => order.supplier_name },
  { header: 'Expected', className: 'whitespace-nowrap', render: (order) => formatDate(order.expected_date) },
  { header: 'Status', render: (order) => <OrderStatus order={order} /> },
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
        {may('order') && (
          <Button
            onClick={() => navigate(`/procurement/orders/new?requisition=${requisition.requisition_id}`)}
          >
            Create order
          </Button>
        )}
        {may('revise') &&
          (requisition.status === 'rejected' ? (
            <Button disabled={revise.isPending} onClick={() => revise.mutate()}>
              Revise
            </Button>
          ) : (
            <Button look="secondary" onClick={() => open(ReviseDialog)}>
              Revise
            </Button>
          ))}
      </div>
      {requisition.blocked_reason && <p className="text-ink-soft">{requisition.blocked_reason}</p>}
      <ErrorMessage>{revise.error?.message}</ErrorMessage>
      {dialog && <dialog.Dialog requisition={dialog.requisition} path={path} onClose={close} />}
    </div>
  );
}
