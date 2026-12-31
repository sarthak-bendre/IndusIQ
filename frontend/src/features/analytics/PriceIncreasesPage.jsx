import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import DownloadButton from '../../components/DownloadButton.jsx';
import KpiCard, { KpiBoard } from '../../components/KpiCard.jsx';
import { formatDate, formatMoney, formatQuantity, formatRupees } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { usePeriod } from '../../lib/usePeriod.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';
import PeriodFilter from './PeriodFilter.jsx';

const PATH = '/analytics/price-increases';

function columns(can) {
  /** An order: its number, when it was sent and to whom. */
  const order = ({ po_id: id, number, sent_at: sentAt, supplier_name: supplier }) => (
    <>
      <p>
        {can(...CAN_VIEW_ORDERS) ? (
          <Link to={`/procurement/orders/${id}`} className="text-link">
            {number}
          </Link>
        ) : (
          number
        )}
      </p>
      <p className="mt-0.5">{supplier}</p>
      <p className="text-sm text-ink-soft">{formatDate(sentAt)}</p>
    </>
  );
  return [
    { header: 'Material', className: 'min-w-44', render: (line) => <MaterialName item={line} /> },
    { header: 'Order', className: 'min-w-44', render: order },
    {
      header: 'Price',
      isNumber: true,
      render: (line) => (
        <>
          <p>{formatMoney(line.unit_price)}</p>
          <p className="text-sm text-ink-soft">{formatMoney(line.last_order.unit_price)} before</p>
        </>
      ),
    },
    {
      header: 'Increase',
      isNumber: true,
      render: (line) => <p className="font-semibold">{Number(line.increase_percent)}%</p>,
    },
    {
      header: 'Extra cost',
      isNumber: true,
      render: (line) => (
        <>
          <p>{formatMoney(line.extra_cost)}</p>
          <p className="text-sm text-ink-soft">for {formatQuantity(line.quantity, line.unit)}</p>
        </>
      ),
    },
    { header: 'Order before', className: 'min-w-44', render: (line) => order(line.last_order) },
  ];
}

export default function PriceIncreasesPage() {
  const { can } = useAuth();
  const { period, filters, setFilters } = usePeriod();
  const increases = useList(PATH, { ...period, page: filters.page });
  const { data, error } = increases;

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Price increases</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        Each price is compared with the last order for the same material, from whichever supplier. An
        increase is a reason to ask, not a mistake: the market, the quality or the quantity may explain it.
      </p>
      <PeriodFilter period={period} onChange={setFilters} error={error} />
      {data && (
        <KpiBoard label="Price increase figures" isTwoWide>
          <KpiCard
            label="Extra cost"
            value={formatRupees(data.extra_cost)}
            note="The difference in price times the quantity, for all increases below"
          />
          <KpiCard
            label="Increases"
            value={data.total}
            note={`Orders sent in this period at a price that rose by ${Number(data.limit_percent)}% or more`}
          />
        </KpiBoard>
      )}
      <div className="mt-10 mb-4 flex justify-end">
        <DownloadButton path={`${PATH}/export`} params={period} />
      </div>
      <DataTable
        label="Price increases"
        columns={columns(can)}
        query={increases}
        rowKey={(line) => line.po_item_id}
        emptyText="No price rose clearly in this period."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
