import { Link, useNavigate } from 'react-router';

import Can from '../../auth/Can.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, statusOptions } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDate, formatQuantity } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { PLAN_STATUSES, PlanStatus } from './status.jsx';

const PRODUCT = {
  header: 'Plan',
  className: 'min-w-52',
  render: (plan) => (
    <>
      <PlanLink plan={plan} />
      <p className="mt-0.5">{plan.product_name}</p>
    </>
  ),
};
export const PLAN_COLUMNS = [
  { header: 'Plan', render: (plan) => <PlanLink plan={plan} /> },
  { header: 'Quantity', isNumber: true, render: (plan) => formatQuantity(plan.planned_quantity, 'pcs') },
  { header: 'Start', className: 'whitespace-nowrap', render: (plan) => formatDate(plan.start_date) },
  { header: 'Due', className: 'whitespace-nowrap', render: (plan) => formatDate(plan.due_date) },
  { header: 'Status', className: 'min-w-44', render: (plan) => <PlanStatus plan={plan} /> },
];

function PlanLink({ plan }) {
  return (
    <Link to={`/production/plans/${plan.plan_id}`} className="text-link">
      {plan.number}
    </Link>
  );
}

export default function PlansPage() {
  const navigate = useNavigate();
  const [filters, setFilters] = useUrlFilters();
  const plans = useList('/production/plans', filters);
  const bind = (name) => ({
    value: filters[name] ?? '',
    onChange: (event) => setFilters({ [name]: event.target.value }),
  });

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Production plans</h1>
        <Can permission="production.manage">
          <Button onClick={() => navigate('new')}>New plan</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1.2fr_1.2fr]">
        <SearchBox
          label="Search number, product or note"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField label="Status" options={statusOptions(PLAN_STATUSES)} {...bind('status')} />
        <FormField
          label="Sort by"
          options={[
            { value: '', label: 'Newest first' },
            { value: 'start_date', label: 'Start, earliest first' },
          ]}
          {...bind('sort')}
        />
      </div>
      <DataTable
        label="Production plans"
        columns={[PRODUCT, ...PLAN_COLUMNS.slice(1)]}
        query={plans}
        rowKey={(plan) => plan.plan_id}
        emptyText="No plans here. Change the filters to see others."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
