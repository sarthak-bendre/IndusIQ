import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { CAN_SEE_VALUE, CAN_VIEW_REQUISITIONS } from '../procurement/access.js';
import { CancelDialog, CloseDialog, SendDialog } from './dialogs.jsx';
import { DeliveryStatus, ORDER_STATUSES, OrderStatus } from './OrderStatus.jsx';

export default function OrderPage() {
  const { orderId } = useParams();
  const { can } = useAuth();
  const path = `/procurement/purchase-orders/${orderId}`;
  const { data: order, error } = useRecord(path);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!order) return <p role="status">Loading</p>;

  const seesValue = can(...CAN_SEE_VALUE);
  const wasSent = Boolean(order.sent_at);

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="wide-heading text-3xl md:text-4xl">{order.number}</h1>
          <p className="mt-1 text-lg">{order.supplier_name}</p>
          <div className="mt-3">
            <OrderStatus order={order} />
          </div>
        </div>
        <Actions order={order} path={path} />
      </div>
      <div className="grid items-start gap-x-10 lg:grid-cols-2">
        <DetailList
          details={[
            ['Requisition', <RequisitionLink key="requisition" order={order} />],
            ['Deliver to', `${order.warehouse_code}, ${order.warehouse_name}`],
            ['Expected', formatDate(order.expected_date)],
            ['Total value', seesValue ? formatMoney(order.total_value) : null],
          ]}
        />
        <DetailList
          details={[
            ['Written by', order.created_by_name],
            ['Sent', wasSent ? formatDateTime(order.sent_at) : 'Not yet'],
            [ORDER_STATUSES[order.status].label, order.ended_at && formatDateTime(order.ended_at)],
            ['Reason', order.end_reason],
            ['Note', order.note],
          ]}
        />
      </div>
      <section>
        <h2 className="wide-heading mb-4 text-2xl">Materials</h2>
        <Table
          label="Materials"
          columns={[...ORDERED, ...(wasSent ? PROGRESS : []), ...(seesValue ? PRICE : [])]}
          rows={order.items}
          rowKey={(item) => item.po_item_id}
        />
      </section>
      {wasSent && (
        <section>
          <h2 className="wide-heading mb-4 text-2xl">Deliveries</h2>
          <Table
            label="Deliveries"
            columns={DELIVERIES}
            rows={order.receipts}
            rowKey={(delivery) => delivery.receipt_id}
            emptyText="Nothing has arrived yet."
          />
        </section>
      )}
    </div>
  );
}

function RequisitionLink({ order }) {
  const { can } = useAuth();
  if (!can(...CAN_VIEW_REQUISITIONS)) return order.requisition_number;
  return (
    <Link to={`/procurement/requisitions/${order.requisition_id}`} className="text-link">
      {order.requisition_number}
    </Link>
  );
}

const amount = (header, name) => ({
  header,
  isNumber: true,
  render: (item) => formatQuantity(item[name], item.unit),
});
const ORDERED = [
  { header: 'Material', className: 'min-w-44', render: (item) => <MaterialName item={item} /> },
  amount('Ordered', 'quantity'),
];
const PROGRESS = [
  amount('Accepted', 'accepted_quantity'),
  amount('Rejected', 'rejected_quantity'),
  amount('To inspect', 'waiting_quantity'),
  { ...amount('Still due', 'due_quantity'), className: 'font-semibold' },
];
const PRICE = [
  {
    header: 'Value',
    isNumber: true,
    render: (item) => (
      <>
        <p>{formatMoney(item.value)}</p>
        <p className="text-sm text-ink-soft">
          {formatMoney(item.unit_price)} per {oneUnit(item.unit)}
        </p>
      </>
    ),
  },
];

const DELIVERIES = [
  {
    header: 'Delivery',
    render: (delivery) => (
      <>
        <Link to={`/procurement/deliveries/${delivery.receipt_id}`} className="text-link">
          {delivery.number}
        </Link>
        {delivery.delivery_note && <p className="mt-0.5">{delivery.delivery_note}</p>}
      </>
    ),
  },
  { header: 'Arrived', className: 'whitespace-nowrap', render: (delivery) => formatDate(delivery.received_on) },
  {
    header: 'What arrived',
    render: ({ items }) => items.map((item) => <p key={item.receipt_item_id}>{describeArrival(item)}</p>),
  },
  {
    header: 'Status',
    className: 'whitespace-nowrap',
    render: (delivery) => <DeliveryStatus delivery={delivery} />,
  },
];

function describeArrival(item) {
  const arrived = `${item.material_code}, ${formatQuantity(item.quantity, item.unit)}`;
  if (!Number(item.rejected_quantity)) return arrived;
  return `${arrived}, of which ${formatQuantity(item.rejected_quantity, item.unit)} rejected: ${item.reason}`;
}

function Actions({ order, path }) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [dialog, setDialog] = useState(null);
  // Keeps the version that was on screen, so nobody sends something they have not seen.
  const open = (Dialog) => setDialog({ Dialog, order });
  const may = (action) => order.actions.includes(action);

  return (
    <div className="flex flex-wrap gap-3">
      {may('send') && <Button onClick={() => open(SendDialog)}>Mark as sent</Button>}
      {may('receive') && <Button onClick={() => navigate('receive')}>Record a delivery</Button>}
      {may('edit') && (
        <Button look="secondary" onClick={() => navigate('edit')}>
          Edit
        </Button>
      )}
      {can('supplier.view_prices') && (
        <Button look="secondary" onClick={() => navigate('print')}>
          Print
        </Button>
      )}
      {may('close') && (
        <Button look="secondary" onClick={() => open(CloseDialog)}>
          Close order
        </Button>
      )}
      {may('cancel') && (
        <Button look="secondary" onClick={() => open(CancelDialog)}>
          Cancel order
        </Button>
      )}
      {dialog && <dialog.Dialog order={dialog.order} path={path} onClose={() => setDialog(null)} />}
    </div>
  );
}
