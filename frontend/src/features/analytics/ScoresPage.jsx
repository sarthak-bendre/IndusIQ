import { Link } from 'react-router';

import DownloadButton from '../../components/DownloadButton.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import Table from '../../components/Table.jsx';
import { useList } from '../../lib/records.js';
import { usePeriod } from '../../lib/usePeriod.js';
import PeriodFilter from './PeriodFilter.jsx';
import { PARTS } from './scoreParts.js';

const PATH = '/analytics/suppliers';

const columns = (search) => [
  {
    header: 'Supplier',
    className: 'min-w-52',
    render: (supplier) => (
      <Link to={`/analytics/suppliers/${supplier.supplier_id}${search}`} className="text-link">
        {supplier.supplier_name}
      </Link>
    ),
  },
  {
    header: 'Score',
    className: 'min-w-36',
    render: ({ score }) =>
      score === null ? <p className="text-ink-soft">Too few orders</p> : <Score value={score} />,
  },
  ...PARTS.map(({ name, label }) => ({
    header: label,
    isNumber: true,
    render: (supplier) => (supplier[name] === null ? 'No data' : Number(supplier[name])),
  })),
  {
    header: 'Orders on time',
    isNumber: true,
    render: (supplier) => `${supplier.orders_on_time} of ${supplier.orders_due}`,
  },
];

function Score({ value }) {
  return (
    <>
      <p className="font-semibold">{Number(value)}</p>
      <div aria-hidden="true" className="mt-1 h-2 w-28 rounded-r-sm bg-scribe">
        <div className="h-full rounded-r-sm bg-chart" style={{ width: `${value}%` }} />
      </div>
    </>
  );
}

export default function ScoresPage() {
  const { period, search, setFilters } = usePeriod();
  const { data, error, isPlaceholderData } = useList(PATH, period);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Supplier scores</h1>
      <PeriodFilter period={period} onChange={setFilters} error={error} />
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {!data && !error && <p role="status">Loading</p>}
      {data && (
        <div className={isPlaceholderData ? 'opacity-60' : ''}>
          <p className="mb-2 text-xl">
            {`${total(data.suppliers, 'orders_on_time')} of ${total(data.suppliers, 'orders_due')} `}
            orders that were due arrived on time.
          </p>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
            <p className="max-w-prose text-ink-soft">
              From 0 to 100: {describeWeights(data.weights)}. A supplier needs {data.orders_needed} orders
              that were due before it gets a score. Open one to see where its score comes from.
            </p>
            <DownloadButton path={`${PATH}/export`} params={period} />
          </div>
          <Table
            label="Supplier scores"
            columns={columns(search)}
            rows={data.suppliers}
            rowKey={(supplier) => supplier.supplier_id}
            emptyText="No orders were due and no goods arrived in this period."
          />
        </div>
      )}
    </>
  );
}

const total = (suppliers, name) => suppliers.reduce((sum, supplier) => sum + supplier[name], 0);

/** "35% delivery, 30% quality, 20% cost and 15% reliability" */
function describeWeights(weights) {
  const parts = PARTS.map(({ name, label }) => `${Number(weights[name])}% ${label.toLowerCase()}`);
  return `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`;
}
