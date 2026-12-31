import DataTable from '../../components/DataTable.jsx';
import DownloadButton from '../../components/DownloadButton.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import KpiCard, { KpiBoard } from '../../components/KpiCard.jsx';
import { formatDate, formatMoney, formatMonth, formatQuantity, formatRupees } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { usePeriod } from '../../lib/usePeriod.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import BarList from './BarList.jsx';
import CategoryFilter from './CategoryFilter.jsx';
import MonthChart from './MonthChart.jsx';
import PeriodFilter from './PeriodFilter.jsx';

const PATH = '/analytics/inventory';

const COLUMNS = [
  { header: 'Material', className: 'min-w-44', render: (item) => <MaterialName item={item} /> },
  { header: 'Category', render: (item) => item.category },
  { header: 'In stock', isNumber: true, render: (item) => formatQuantity(item.quantity, item.unit) },
  { header: 'Standard cost', isNumber: true, render: (item) => formatMoney(item.standard_cost) },
  { header: 'Value', isNumber: true, render: (item) => formatMoney(item.value) },
];

export default function StockReportPage() {
  const { period, filters, setFilters } = usePeriod();
  const { data, error, isPlaceholderData } = useList(PATH, period);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Stock value</h1>
      <PeriodFilter period={period} onChange={setFilters} error={error} />
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {!data && !error && <p role="status">Loading</p>}
      {data && (
        <div className={`space-y-10 ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <Report data={data} />
          <Materials
            day={data.to_date}
            categories={data.by_category}
            params={{ ...period, category: filters.category }}
            page={filters.page}
            setFilters={setFilters}
          />
        </div>
      )}
    </>
  );
}

function Report({ data }) {
  const lastDay = formatDate(data.to_date);
  return (
    <>
      <KpiBoard label="Stock figures" isTwoWide>
        <KpiCard
          label={`Value on ${lastDay}`}
          value={formatRupees(data.stock_value)}
          note="Quantity in stock times standard cost"
        />
        <KpiCard
          label="Used in this period"
          value={formatRupees(data.used_value)}
          note="Everything issued from stock, at standard cost"
        />
        <KpiCard
          label="Turnover"
          value={data.turnover === null ? 'No stock' : `${Number(data.turnover).toFixed(2)} times`}
          note={`What was used, divided by the average stock of ${formatRupees(data.average_value)}`}
        />
        <KpiCard
          label="Lasts for"
          value={data.days_of_stock === null ? 'Nothing used' : `${Math.round(data.days_of_stock)} days`}
          note="The average stock, divided by what is used in a day"
        />
      </KpiBoard>
      <MonthChart
        title="Value at the end of each month"
        rows={data.value_by_month.map(({ day, value }) => ({
          name: day === data.to_date ? lastDay : formatMonth(day),
          amount: value,
        }))}
      >
        <p className="mt-3 max-w-prose text-sm text-ink-soft">
          All quantities are valued at today&apos;s standard cost, so the columns change only when the
          stock does. The average also counts the value at the start, {formatRupees(data.opening_value)}.
        </p>
      </MonthChart>
      <div className="grid gap-10 xl:grid-cols-2">
        <BarList title="By category" rows={data.by_category} emptyText="No stock on that day." />
        <BarList title="By warehouse" rows={data.by_warehouse} emptyText="No stock on that day." />
      </div>
    </>
  );
}

function Materials({ day, categories, params, page, setFilters }) {
  const materials = useList(`${PATH}/materials`, { ...params, page });

  return (
    <section>
      <h2 className="wide-heading text-2xl">In stock on {formatDate(day)}</h2>
      <div className="my-4 flex flex-wrap items-end justify-between gap-4">
        <CategoryFilter categories={categories} value={params.category} setFilters={setFilters} />
        <DownloadButton path={`${PATH}/export`} params={params} />
      </div>
      <DataTable
        label="In stock"
        columns={COLUMNS}
        query={materials}
        rowKey={(item) => item.material_id}
        emptyText="Nothing was in stock. Change the dates or the category."
        onPageChange={(next) => setFilters({ page: String(next) })}
      />
    </section>
  );
}
