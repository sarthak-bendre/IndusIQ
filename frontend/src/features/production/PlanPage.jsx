import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatQuantity } from '../../lib/format.js';
import { useList, useRecord } from '../../lib/records.js';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';
import { useRequest } from '../procurement/useRequest.js';
import {
  CancelPlanDialog,
  CompleteDialog,
  ConfirmPlanDialog,
  ReleaseDialog,
  ReserveDialog,
  StartDialog,
} from './planDialogs.jsx';
import { amount, isWanted, MATERIAL, shortColumns, Small } from './shortageColumns.jsx';
import { PLAN_STATUSES, PlanStatus } from './status.jsx';

export default function PlanPage() {
  const { planId } = useParams();
  const { can } = useAuth();
  const path = `/production/plans/${planId}`;
  const { data: plan, error } = useRecord(path);
  // Once it has started, everything is reserved or issued, so nothing can be short.
  const mayBeShort = ['draft', 'confirmed'].includes(plan?.status) && can('shortage.view');
  const requirements = useList(`${path}/requirements`, undefined, { enabled: mayBeShort });

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!plan) return <p role="status">Loading</p>;

  const needs = mayBeShort ? requirements.data : null;
  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="wide-heading text-3xl md:text-4xl">{plan.number}</h1>
          <p className="mt-1 text-lg">
            {formatQuantity(plan.planned_quantity, 'pcs')} of {plan.product_name}
          </p>
          <div className="mt-3">
            <PlanStatus plan={plan} />
          </div>
        </div>
        <Actions plan={plan} path={path} needs={needs} />
      </div>
      <div className="grid items-start gap-x-10 lg:grid-cols-2">
        <DetailList
          details={[
            [
              'Product',
              <Link key="product" to={`/production/products/${plan.product_id}`} className="text-link">
                {plan.product_code}
              </Link>,
            ],
            ['BOM', <BomLink key="bom" plan={plan} needs={needs} />],
            ['Start', formatDate(plan.start_date)],
            ['Due', formatDate(plan.due_date)],
          ]}
        />
        <DetailList
          details={[
            ['Planned by', plan.created_by_name],
            ['Confirmed', plan.confirmed_at ? formatDateTime(plan.confirmed_at) : 'Not yet'],
            ['Started', plan.started_at && formatDateTime(plan.started_at)],
            [PLAN_STATUSES[plan.status].label, plan.ended_at && formatDateTime(plan.ended_at)],
            ['Reason', plan.end_reason],
            ['Note', plan.note],
          ]}
        />
      </div>
      <section>
        <h2 className="wide-heading mb-4 text-2xl">Materials</h2>
        {mayBeShort ? (
          <Shortages plan={plan} requirements={requirements} />
        ) : (
          <Table
            label="Materials"
            columns={[MATERIAL, NEEDED, RESERVED, ISSUED]}
            rows={plan.materials}
            rowKey={(item) => item.material_id}
            emptyText="What it needs is fixed when the plan is confirmed."
          />
        )}
      </section>
    </div>
  );
}

const NEEDED = amount('Needed', 'gross_quantity');
const ISSUED = amount('Issued', 'issued_quantity');
const RESERVED = amount('Reserved', 'reserved_quantity', (item) =>
  item.reservations.map((held) => (
    <Small key={held.warehouse_id}>
      {item.reservations.length > 1 && formatQuantity(held.quantity, item.unit)} in{' '}
      <span className="whitespace-nowrap">{held.warehouse_code}</span>
    </Small>
  )),
);
const USABLE = amount('Usable', 'usable_quantity', (item) => (
  <>
    {Number(item.reserved_for_others) > 0 && (
      <Small>{formatQuantity(item.reserved_for_others, item.unit)} held for other plans</Small>
    )}
    {Number(item.wanted_by_others) > 0 && (
      <Small>Other plans want {formatQuantity(item.wanted_by_others, item.unit)}</Small>
    )}
  </>
));
const INCOMING = amount('Incoming', 'incoming_quantity', (item) =>
  item.incoming_orders.map((order) => (
    <Small key={order.po_id}>
      <span className="whitespace-nowrap">
        <OrderLink order={order} />
      </span>
      , {order.is_late ? 'late' : formatDate(order.expected_date)}
    </Small>
  )),
);

function Shortages({ plan, requirements }) {
  const { data, error } = requirements;
  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;
  if (data.problem) {
    return (
      <p className="max-w-prose">
        {data.problem} Add one on the{' '}
        <Link to={`/production/products/${plan.product_id}`} className="text-link">
          product&apos;s page
        </Link>
        .
      </p>
    );
  }
  const isDraft = plan.status === 'draft';
  const reservations = Object.fromEntries(plan.materials.map((item) => [item.material_id, item.reservations]));
  const rows = data.items.map((item) => ({
    ...item,
    ...item.stock,
    reservations: reservations[item.material_id] ?? [],
  }));

  return (
    <>
      <p className="mb-4 max-w-prose text-ink-soft">
        Shortage is what is needed, minus usable stock and deliveries due before{' '}
        {formatDate(plan.start_date)}. The last column also refills the safety stock.
      </p>
      <Table
        label="Materials"
        columns={[MATERIAL, NEEDED, !isDraft && RESERVED, USABLE, INCOMING, ...shortColumns()].filter(Boolean)}
        rows={rows}
        rowKey={(item) => item.material_id}
      />
    </>
  );
}

function BomLink({ plan, needs }) {
  // A draft has no fixed version yet, only the one that applies on its start date.
  const { bom_id: id, bom_version: version } = plan.bom_id ? plan : (needs ?? {});
  if (!id) return 'Chosen when the plan is confirmed';
  return (
    <Link to={`/production/products/${plan.product_id}/boms/${id}`} className="text-link">
      Version {version}
    </Link>
  );
}

function OrderLink({ order }) {
  const { can } = useAuth();
  if (!can(...CAN_VIEW_ORDERS)) return order.number;
  return (
    <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
      {order.number}
    </Link>
  );
}

function Actions({ plan, path, needs }) {
  const navigate = useNavigate();
  const request = useRequest();
  const [dialog, setDialog] = useState(null);
  // Keeps the version that was on screen, so nobody confirms something they have not seen.
  const open = (Dialog) => setDialog({ Dialog, plan });
  const may = (action) => plan.actions.includes(action);
  const wanted =
    plan.status === 'confirmed'
      ? (needs?.items ?? []).map((item) => ({ ...item, ...item.stock })).filter(isWanted)
      : [];

  return (
    <div className="flex flex-wrap gap-3">
      {may('confirm') && <Button onClick={() => open(ConfirmPlanDialog)}>Confirm plan</Button>}
      {may('reserve') && <Button onClick={() => open(ReserveDialog)}>Reserve stock</Button>}
      {may('start') && <Button onClick={() => open(StartDialog)}>Start production</Button>}
      {may('issue') && <Button onClick={() => navigate('issue')}>Issue materials</Button>}
      {may('complete') && <Button onClick={() => open(CompleteDialog)}>Complete plan</Button>}
      {request && wanted.length > 0 && (
        <Button
          look="secondary"
          onClick={() =>
            request({ justification: `Materials for ${plan.number}`, start: plan.start_date, items: wanted })
          }
        >
          Request what is short
        </Button>
      )}
      {may('edit') && (
        <Button look="secondary" onClick={() => navigate('edit')}>
          Edit
        </Button>
      )}
      {may('release') && (
        <Button look="secondary" onClick={() => open(ReleaseDialog)}>
          Release stock
        </Button>
      )}
      {may('cancel') && (
        <Button look="secondary" onClick={() => open(CancelPlanDialog)}>
          Cancel plan
        </Button>
      )}
      {dialog && <dialog.Dialog plan={dialog.plan} path={path} onClose={() => setDialog(null)} />}
    </div>
  );
}
