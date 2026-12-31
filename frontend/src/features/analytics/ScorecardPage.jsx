import { useState } from 'react';
import { Link, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatPercent } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { usePeriod } from '../../lib/usePeriod.js';
import { CAN_VIEW_SUPPLIERS } from '../masterdata/access.js';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';
import { goodsColumns } from './goodsColumns.jsx';
import PeriodFilter from './PeriodFilter.jsx';
import { shares } from './scoreParts.js';

// 15% of 93.3 is 13.995, which a computer holds as slightly less. The tiny extra makes it 14, not 13.99.
const twoPlaces = (number) => Number((number + 1e-9).toFixed(2));

const PART_COLUMNS = [
  {
    header: 'Part',
    className: 'min-w-60',
    render: ({ label, meaning }) => (
      <>
        <p className="font-medium">{label}</p>
        <p className="text-sm text-ink-soft">{meaning}</p>
      </>
    ),
  },
  { header: 'Points', isNumber: true, render: ({ points }) => (points === null ? 'No data' : Number(points)) },
  { header: 'Weight', isNumber: true, render: ({ weight }) => `${twoPlaces(weight)}%` },
  { header: 'Adds', isNumber: true, render: ({ adds }) => twoPlaces(adds) },
];

export default function ScorecardPage() {
  const { supplierId } = useParams();
  const { can } = useAuth();
  const { period, setFilters } = usePeriod();
  const path = `/suppliers/${supplierId}/performance`;
  const { data, error, isPlaceholderData } = useList(path, period);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">{data?.supplier_name ?? 'Supplier score'}</h1>
      {can(...CAN_VIEW_SUPPLIERS) && (
        <p className="mt-2">
          <Link to={`/suppliers/${supplierId}`} className="text-link">
            Contact details and prices
          </Link>
        </p>
      )}
      <PeriodFilter period={period} onChange={setFilters} error={error} />
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {!data && !error && <p role="status">Loading</p>}
      {data && (
        <div className={`space-y-10 ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <Score performance={data} />
          {/* The key starts both lists at their first page when the dates change. */}
          <DueOrders key={`orders ${period.from} ${period.to}`} path={`${path}/orders`} period={period} />
          <Goods key={`goods ${period.from} ${period.to}`} path={`${path}/goods`} period={period} />
        </div>
      )}
    </>
  );
}

function Score({ performance }) {
  const { score, orders_due: due, lines_inspected: lines, orders_needed: needed } = performance;
  const parts = shares(performance);
  return (
    <section>
      <h2 className="wide-heading text-2xl">Score</h2>
      <p className="my-3">
        {score === null ? (
          <span className="text-xl">Too few orders for a score</span>
        ) : (
          <>
            <span className="wide-heading text-5xl proportional-nums">{Number(score)}</span>
            <span className="ml-2 text-ink-soft">out of 100</span>
          </>
        )}
      </p>
      <p className="mb-4 max-w-prose text-ink-soft">
        {`${count(due, 'order')} due and ${count(lines, 'delivered line')} inspected `}
        {`from ${formatDate(performance.from_date)} to ${formatDate(performance.to_date)}. `}
        {score === null
          ? `It takes ${needed} orders, because one late lorry would decide everything.`
          : 'Points times weight gives what each part adds. Together they are the score.'}
      </p>
      <Table label="Parts of the score" columns={PART_COLUMNS} rows={parts} rowKey={({ name }) => name} />
    </section>
  );
}

const count = (number, word) => `${number} ${word}${number === 1 ? '' : 's'}`;

function DueOrders({ path, period }) {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const orders = useList(path, { ...period, page });
  const columns = [
    {
      header: 'Order',
      render: (order) =>
        can(...CAN_VIEW_ORDERS) ? (
          <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
            {order.number}
          </Link>
        ) : (
          order.number
        ),
    },
    {
      header: 'Agreed day',
      className: 'whitespace-nowrap',
      render: (order) => formatDate(order.expected_date),
    },
    {
      header: 'Last delivery',
      className: 'whitespace-nowrap',
      render: ({ last_received_on: day }) => (day ? formatDate(day) : 'None'),
    },
    { header: 'Arrived', isNumber: true, render: (order) => formatPercent(order.arrived_percent) },
    { header: 'Result', className: 'whitespace-nowrap', render: (order) => <Result order={order} /> },
  ];

  return (
    <section>
      <h2 className="wide-heading text-2xl">Orders that were due</h2>
      <p className="mt-1 mb-4 max-w-prose text-ink-soft">
        Delivery and reliability come from these. An order counts once its agreed day is over, or as soon as
        everything has arrived.
      </p>
      <DataTable
        label="Orders that were due"
        columns={columns}
        query={orders}
        rowKey={(order) => order.po_id}
        emptyText="No order was due in this period."
        onPageChange={setPage}
      />
    </section>
  );
}

function Result({ order }) {
  if (order.is_on_time) return <StatusBadge tone="good">On time</StatusBadge>;
  return <StatusBadge tone="bad">{order.is_complete ? 'Late' : 'Not complete'}</StatusBadge>;
}

function Goods({ path, period }) {
  const { can } = useAuth();
  const [page, setPage] = useState(1);
  const goods = useList(path, { ...period, page });

  return (
    <section>
      <h2 className="wide-heading text-2xl">Inspected goods</h2>
      <p className="mt-1 mb-4 max-w-prose text-ink-soft">Quality and cost come from these.</p>
      <DataTable
        label="Inspected goods"
        columns={goodsColumns(can, { withSupplier: false })}
        query={goods}
        rowKey={(line) => line.receipt_item_id}
        emptyText="No goods were inspected in this period."
        onPageChange={setPage}
      />
    </section>
  );
}
