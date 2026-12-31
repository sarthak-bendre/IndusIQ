import { Link } from 'react-router';

import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDate, formatQuantity } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { useRequest } from '../procurement/useRequest.js';
import { amount, isWanted, MATERIAL, shortColumns } from './shortageColumns.jsx';

const SHORT_FROM = {
  header: 'Short from',
  className: 'min-w-32',
  render: ({ short_from: day, plans }) => (
    <>
      <p>{day ? formatDate(day) : 'Safety stock only'}</p>
      <ul aria-label="Needed by" className="text-sm">
        {plans.map((plan) => (
          <li key={plan.plan_id} className="mr-2 inline-block">
            <Link to={`/production/plans/${plan.plan_id}`} className="text-link">
              {plan.number}
            </Link>
          </li>
        ))}
      </ul>
    </>
  ),
};

export default function ShortagesPage() {
  const [filters, setFilters] = useUrlFilters();
  // As many as one requisition can hold, so that all of them can be requested together.
  const shortages = useList('/production/shortages', { ...filters, page_size: 100 });
  const request = useRequest();
  const wanted = shortages.data?.items.filter(isWanted) ?? [];

  const requestButton = (item) => {
    const quantity = formatQuantity(item.to_request_quantity, item.unit);
    return (
      <Button
        look="text"
        aria-label={`Request ${quantity} of ${item.material_code}`}
        onClick={() => request(describe([item]))}
      >
        Request {quantity}
      </Button>
    );
  };
  const columns = [
    MATERIAL,
    amount('Needed', 'needed_quantity'),
    amount('Usable', 'usable_quantity'),
    amount('Incoming', 'incoming_quantity'),
    ...shortColumns((item) => request && isWanted(item) && requestButton(item)),
    SHORT_FROM,
  ];

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Shortages</h1>
        {request && wanted.length > 1 && (
          <Button onClick={() => request(describe(wanted))}>Request all {wanted.length}</Button>
        )}
      </div>
      <div className="my-6 max-w-prose space-y-2 text-ink-soft">
        <p>
          What the confirmed plans need together, minus usable stock and deliveries that are due before
          production starts.
        </p>
        <p className="flex flex-wrap gap-x-5 gap-y-1">
          <StatusBadge tone="bad">Stops production.</StatusBadge>
          <StatusBadge tone="waiting">Refills the safety stock as well.</StatusBadge>
        </p>
      </div>
      <DataTable
        label="Shortages"
        columns={columns}
        query={shortages}
        rowKey={(item) => item.material_id}
        emptyText="Nothing is short. Every confirmed plan has what it needs."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}

function describe(items) {
  const plans = items.flatMap((item) => item.plans);
  const numbers = [...new Set(plans.map(({ number }) => number))].sort();
  const shortDays = items.map((item) => item.short_from).filter(Boolean);
  // Nothing stops production if only the safety stock is touched. Then the first plan sets the date.
  const days = shortDays.length > 0 ? shortDays : plans.map((plan) => plan.start_date);
  return { justification: `Materials for ${numbers.join(', ')}`, start: days.sort()[0], items };
}
