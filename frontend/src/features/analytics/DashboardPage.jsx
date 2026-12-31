import { useAuth } from '../../auth/authContext.js';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import KpiCard, { KpiBoard } from '../../components/KpiCard.jsx';
import { formatDate, formatMonth, formatPercent, formatRupees } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';
import MonthChart from './MonthChart.jsx';

/*
 * The API leaves out what the role may not open. Each card leads to the list it was counted from.
 * tone: the lamp when there is something. It is green when there is nothing.
 */
const WORK = [
  {
    name: 'to_approve',
    label: 'Waiting for your approval',
    note: 'Requisitions that you decide about',
    to: '/procurement/approvals',
    tone: 'waiting',
  },
  {
    name: 'to_inspect',
    label: 'Deliveries to inspect',
    note: 'They become stock after the inspection',
    to: '/procurement/deliveries?status=pending_inspection',
    tone: 'waiting',
  },
  {
    name: 'shortages',
    label: 'Material shortages',
    note: 'For the confirmed plans and the safety stock',
    to: '/production/shortages',
    tone: 'bad',
  },
  {
    name: 'late_orders',
    label: 'Late orders',
    note: 'The agreed day is over, and goods are missing',
    to: '/procurement/orders?late=true',
    tone: 'bad',
  },
  {
    name: 'to_reorder',
    label: 'Materials to reorder',
    note: 'Down to their reorder point',
    to: '/inventory/reorder',
    tone: 'waiting',
  },
  {
    name: 'open_orders',
    label: 'Open orders',
    note: 'With the supplier, and something is still to come',
    to: '/procurement/orders?status=open',
  },
];

export default function DashboardPage() {
  const { user } = useAuth();
  const { data, error } = useRecord('/analytics/dashboard');

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Dashboard</h1>
      <div className="mt-6 space-y-10">
        {error && <ErrorMessage>{error.message}</ErrorMessage>}
        {!data && !error && <p role="status">Loading</p>}
        {data && <Figures data={data} role={user.role_name} />}
      </div>
    </>
  );
}

function Figures({ data, role }) {
  const work = WORK.filter(({ name }) => data[name] !== null);
  const seesSpend = data.stock_value !== null;
  const seesScores = data.orders_due !== null;
  if (work.length === 0 && !seesSpend && !seesScores) {
    return (
      <p className="max-w-prose">
        There are no figures for the role {role}. The menu shows what else you can open.
      </p>
    );
  }
  const thisMonth = new URLSearchParams({ from: data.month_from, to: data.to_date });
  const halfYear = new URLSearchParams({ from: data.from_date, to: data.to_date });

  return (
    <>
      {work.length > 0 && (
        <KpiBoard label="What needs attention">
          {work.map(({ name, tone, ...card }) => (
            <KpiCard key={name} {...card} value={data[name]} tone={tone && (data[name] > 0 ? tone : 'good')} />
          ))}
        </KpiBoard>
      )}
      {(seesSpend || seesScores) && (
        <KpiBoard label="Money and suppliers" isTwoWide={seesSpend && seesScores}>
          {seesSpend && (
            <>
              <KpiCard
                label="Stock value"
                value={formatRupees(data.stock_value)}
                note="Everything in stock, at standard cost"
                to="/analytics/stock"
              />
              <KpiCard
                label="Excess stock"
                value={formatRupees(data.excess_value)}
                note="The part of the stock value that nobody needs"
                to="/analytics/idle-stock?show=excess"
              />
              <KpiCard
                label="Spent this month"
                value={formatRupees(data.month_spend)}
                note={`Accepted goods that arrived since ${formatDate(data.month_from)}`}
                to={`/analytics/spending?${thisMonth}`}
              />
            </>
          )}
          {seesScores && (
            <KpiCard
              label="Orders delivered on time"
              value={formatPercent(data.on_time_percent) ?? 'None due'}
              note={
                `${data.orders_on_time} of ${data.orders_due} orders ` +
                `due since ${formatDate(data.from_date)}`
              }
              to={`/analytics/suppliers?${halfYear}`}
            />
          )}
        </KpiBoard>
      )}
      {data.spend_by_month && (
        <MonthChart
          title="Spending by month"
          rows={data.spend_by_month.map(({ month, amount }) => ({ name: formatMonth(month), amount }))}
        />
      )}
    </>
  );
}
