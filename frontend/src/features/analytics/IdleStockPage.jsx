import DataTable from '../../components/DataTable.jsx';
import DownloadButton from '../../components/DownloadButton.jsx';
import { SearchBox } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import KpiCard, { KpiBoard } from '../../components/KpiCard.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDate, formatQuantity, formatRupees } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import BarList from './BarList.jsx';

const PATH = '/analytics/excess-stock';
const SHOW = [
  { value: '', label: 'Slow and excess' },
  { value: 'slow', label: 'Slow only' },
  { value: 'excess', label: 'Excess only' },
];

/** Some roles see quantities but not what they are worth. */
const Value = ({ children }) =>
  children !== null && <p className="text-sm text-ink-soft">{formatRupees(children)}</p>;

const COLUMNS = [
  { header: 'Material', className: 'min-w-44', render: (item) => <MaterialName item={item} /> },
  {
    header: 'In stock',
    isNumber: true,
    render: (item) => (
      <>
        <p>{formatQuantity(item.on_hand_quantity, item.unit)}</p>
        <Value>{item.stock_value}</Value>
      </>
    ),
  },
  {
    header: 'Oldest since',
    className: 'whitespace-nowrap',
    render: ({ oldest_on: day }) => formatDate(day),
  },
  {
    header: 'Last used',
    className: 'whitespace-nowrap',
    render: ({ last_used_on: day, is_slow: isSlow }) => (
      <>
        <p>{day ? formatDate(day) : 'Never'}</p>
        {isSlow && <StatusBadge tone="waiting">Slow</StatusBadge>}
      </>
    ),
  },
  {
    header: 'Needed',
    isNumber: true,
    render: (item) => formatQuantity(item.kept_quantity, item.unit),
  },
  {
    header: 'Excess',
    isNumber: true,
    render: (item) =>
      Number(item.excess_quantity) > 0 ? (
        <>
          <p className="font-semibold">{formatQuantity(item.excess_quantity, item.unit)}</p>
          <Value>{item.excess_value}</Value>
        </>
      ) : (
        <p className="text-ink-soft">None</p>
      ),
  },
];

export default function IdleStockPage() {
  const [filters, setFilters] = useUrlFilters();
  const stock = useList(PATH, filters);
  const { data } = stock;

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Slow and excess stock</h1>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        The figures are those of today. Slow stock can be there on purpose, such as a spare part for an
        emergency. It is in excess only if there is more of it than anyone needs.
      </p>
      {data && <Figures data={data} />}
      <div className="mt-10 mb-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="w-72">
            <SearchBox
              label="Search material"
              value={filters.search}
              onSearch={(search) => setFilters({ search })}
            />
          </div>
          <div className="w-52">
            <FormField
              label="Show"
              value={filters.show ?? ''}
              options={SHOW}
              onChange={({ target }) => setFilters({ show: target.value })}
            />
          </div>
        </div>
        <DownloadButton path={`${PATH}/export`} params={{ show: filters.show, search: filters.search }} />
      </div>
      <DataTable
        label="Slow and excess stock"
        columns={COLUMNS}
        query={stock}
        rowKey={(item) => item.material_id}
        emptyText="Nothing here. All stock is in use, and there is not too much of anything."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}

const materials = (count) => `${count} ${count === 1 ? 'material' : 'materials'}`;

function Figures({ data }) {
  const seesValue = data.excess_value !== null;
  const excess = `more than the safety stock, the plans and ${data.excess_days} days of use need`;
  const slow = `in stock for ${data.slow_days} days without any use`;
  return (
    <div className="space-y-10">
      <KpiBoard label="Slow and excess figures" isTwoWide>
        <KpiCard
          label="Excess stock"
          value={seesValue ? formatRupees(data.excess_value) : materials(data.excess_count)}
          note={seesValue ? `${materials(data.excess_count)}, ${excess}` : capital(excess)}
        />
        <KpiCard
          label="Slow stock"
          value={seesValue ? formatRupees(data.slow_value) : materials(data.slow_count)}
          note={seesValue ? `${materials(data.slow_count)}, ${slow}` : capital(slow)}
        />
      </KpiBoard>
      {data.by_age && (
        <BarList
          title="All stock by age"
          rows={data.by_age.map((group) => ({ name: ageName(group), amount: group.value }))}
        />
      )}
    </div>
  );
}

const capital = (text) => text[0].toUpperCase() + text.slice(1);

function ageName({ from_days: from, to_days: to }) {
  if (to === null) return `More than ${from - 1} days`;
  return from === 0 ? `Up to ${to} days` : `${from} to ${to} days`;
}
