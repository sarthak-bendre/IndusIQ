import { Link, useNavigate } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDate, formatMoney } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { CAN_SEE_VALUE } from './access.js';
import RequisitionStatus, { STATUSES } from './RequisitionStatus.jsx';

const SHOWN_CODES = 3;

const COLUMNS = [
  {
    header: 'Requisition',
    className: 'min-w-48',
    render: (requisition) => (
      <>
        <Link to={`/procurement/requisitions/${requisition.requisition_id}`} className="text-link">
          {requisition.number}
        </Link>
        <p className="mt-0.5 line-clamp-2">{requisition.justification}</p>
      </>
    ),
  },
  {
    header: 'Materials',
    className: 'whitespace-nowrap',
    render: ({ materials }) => (
      <>
        {materials.slice(0, SHOWN_CODES).map((code) => (
          <p key={code}>{code}</p>
        ))}
        {materials.length > SHOWN_CODES && (
          <p className="text-ink-soft">and {materials.length - SHOWN_CODES} more</p>
        )}
      </>
    ),
  },
  {
    header: 'Raised by',
    render: (requisition) => requisition.requested_by_name,
  },
  {
    header: 'Needed by',
    className: 'whitespace-nowrap',
    render: ({ needed_by: date }) => date && formatDate(date),
  },
];
const VALUE = {
  header: 'Value',
  isNumber: true,
  render: ({ total_value: value }) => (value === null ? 'No price yet' : formatMoney(value)),
};
const STATUS = {
  header: 'Status',
  render: (requisition) => <RequisitionStatus requisition={requisition} />,
};

function RequisitionTable({ label, query, emptyText, onPageChange }) {
  const { can } = useAuth();
  return (
    <DataTable
      label={label}
      columns={[...COLUMNS, can(...CAN_SEE_VALUE) && VALUE, STATUS].filter(Boolean)}
      query={query}
      rowKey={(requisition) => requisition.requisition_id}
      emptyText={emptyText}
      onPageChange={onPageChange}
    />
  );
}

export default function RequisitionsPage() {
  const navigate = useNavigate();
  const [filters, setFilters] = useUrlFilters();
  const requisitions = useList('/procurement/requisitions', filters);
  const bind = (name) => ({
    value: filters[name] ?? '',
    onChange: (event) => setFilters({ [name]: event.target.value }),
  });

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Requisitions</h1>
        <Can permission="requisition.create">
          <Button onClick={() => navigate('/procurement/requisitions/new')}>New requisition</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1.3fr_1fr]">
        <SearchBox
          label="Search number, reason or material"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField
          label="Status"
          options={[
            { value: '', label: 'All' },
            // Ordering starts in Phase 6.
            ...['draft', 'submitted', 'approved', 'rejected'].map((value) => ({
              value,
              label: STATUSES[value].label,
            })),
          ]}
          {...bind('status')}
        />
        <FormField
          label="Raised by"
          options={[
            { value: '', label: 'Anyone' },
            { value: 'true', label: 'Me' },
          ]}
          {...bind('mine')}
        />
      </div>
      <RequisitionTable
        label="Requisitions"
        query={requisitions}
        emptyText="No requisitions here. Change the filters, or write the first one."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}

export function ApprovalsPage() {
  const [filters, setFilters] = useUrlFilters();
  const waiting = useList('/procurement/requisitions', {
    page: filters.page,
    waiting_for_me: true,
    sort: 'created_at',
  });

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">To approve</h1>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        Requisitions waiting for your decision, oldest first. Your own are not listed, because someone
        else must approve them.
      </p>
      <RequisitionTable
        label="To approve"
        query={waiting}
        emptyText="Nothing is waiting for you."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
