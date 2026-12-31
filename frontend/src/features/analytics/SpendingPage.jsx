import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import DownloadButton from '../../components/DownloadButton.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import { SearchBox } from '../../components/filters.jsx';
import KpiCard, { KpiBoard } from '../../components/KpiCard.jsx';
import { formatMonth, formatRupees } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { usePeriod } from '../../lib/usePeriod.js';
import { CAN_VIEW_SCORES } from './access.js';
import BarList from './BarList.jsx';
import CategoryFilter from './CategoryFilter.jsx';
import { goodsColumns } from './goodsColumns.jsx';
import MonthChart from './MonthChart.jsx';
import PeriodFilter from './PeriodFilter.jsx';

const PATH = '/analytics/procurement';

export default function SpendingPage() {
  const { period, search, filters, setFilters } = usePeriod();
  const { data, error, isPlaceholderData } = useList(PATH, period);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Spending</h1>
      <PeriodFilter period={period} onChange={setFilters} error={error} />
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {!data && !error && <p role="status">Loading</p>}
      {data && (
        <div className={`space-y-10 ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <Report data={data} search={search} />
          <Purchases
            categories={data.by_category}
            params={{ ...period, category: filters.category, search: filters.search }}
            page={filters.page}
            setFilters={setFilters}
          />
        </div>
      )}
    </>
  );
}

function Report({ data, search }) {
  const { can } = useAuth();
  const variance = Number(data.price_variance);
  const emptyText = 'No goods were accepted in this period.';
  return (
    <>
      <KpiBoard label="Spending figures">
        <KpiCard
          label="Spent in this period"
          value={formatRupees(data.spend)}
          note="Accepted goods at the price on the order, on the day they arrived"
        />
        <KpiCard
          label={variance > 0 ? 'Paid above standard cost' : 'Paid below standard cost'}
          value={formatRupees(Math.abs(variance))}
          note="The price paid compared with the standard cost, times the quantity"
        />
        <KpiCard label="Orders" value={data.order_count} note="That these goods were ordered with" />
      </KpiBoard>
      <MonthChart
        title="Spending by month"
        rows={data.by_month.map(({ month, amount }) => ({ name: formatMonth(month), amount }))}
      />
      <div className="grid gap-10 xl:grid-cols-2">
        <BarList
          title="By supplier"
          rows={data.by_supplier.map((supplier) => ({
            ...supplier,
            to: can(...CAN_VIEW_SCORES) && `/analytics/suppliers/${supplier.supplier_id}${search}`,
          }))}
          emptyText={emptyText}
        />
        <BarList title="By category" rows={data.by_category} emptyText={emptyText} />
      </div>
    </>
  );
}

function Purchases({ categories, params, page, setFilters }) {
  const { can } = useAuth();
  const purchases = useList(`${PATH}/purchases`, { ...params, page });

  return (
    <section>
      <h2 className="wide-heading text-2xl">What was bought</h2>
      <div className="my-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="w-72">
            <SearchBox
              label="Search supplier or material"
              value={params.search}
              onSearch={(search) => setFilters({ search })}
            />
          </div>
          <CategoryFilter categories={categories} value={params.category} setFilters={setFilters} />
        </div>
        <DownloadButton path={`${PATH}/export`} params={params} />
      </div>
      <DataTable
        label="What was bought"
        columns={goodsColumns(can, { withSupplier: true })}
        query={purchases}
        rowKey={(line) => line.receipt_item_id}
        emptyText="No accepted goods here. Change the dates or the filters."
        onPageChange={(next) => setFilters({ page: String(next) })}
      />
    </section>
  );
}
