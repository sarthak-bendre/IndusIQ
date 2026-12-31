import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import FormField from '../../components/FormField.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDate } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { KINDS } from './describeAlert.js';
import { useMarkSeen } from './hooks.js';

const COLUMNS = [
  {
    header: 'Kind',
    className: 'whitespace-nowrap',
    render: ({ kind }) => <StatusBadge tone={KINDS[kind].tone}>{KINDS[kind].label}</StatusBadge>,
  },
  {
    header: 'What to look at',
    className: 'min-w-52',
    render: ({ kind, details }) => {
      const { title, note, to } = KINDS[kind].describe(details);
      return (
        <>
          <Link to={to} className="text-link">
            {title}
          </Link>
          <p className="mt-0.5 max-w-prose">{note}</p>
        </>
      );
    },
  },
  {
    header: 'Since',
    className: 'whitespace-nowrap',
    render: ({ raised_at: raisedAt, is_new: isNew }) => (
      <>
        <p>{formatDate(raisedAt)}</p>
        {isNew && <p className="text-sm font-semibold">New to you</p>}
      </>
    ),
  },
];

export default function AlertsPage() {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const alerts = useList('/alerts', filters);
  const kinds = Object.entries(KINDS).filter(([, { permissions }]) => can(...permissions));
  // The first page without a filter begins with the newest of all.
  const isComplete = !filters.kind && alerts.data?.page === 1 && !alerts.isPlaceholderData;
  const newest = isComplete ? alerts.data.items[0] : null;
  useMarkSeen(newest?.is_new ? newest.alert_id : null);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Alerts</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        What you can do something about now. An alert goes away by itself as soon as its reason is gone.
      </p>
      {kinds.length > 1 && (
        <div className="mt-6 w-60">
          <FormField
            label="Kind"
            value={filters.kind ?? ''}
            options={[
              { value: '', label: 'All' },
              ...kinds.map(([value, { label }]) => ({ value, label })),
            ]}
            onChange={({ target }) => setFilters({ kind: target.value })}
          />
        </div>
      )}
      <div className="mt-6">
        <DataTable
          label="Alerts"
          columns={COLUMNS}
          query={alerts}
          rowKey={(alert) => alert.alert_id}
          emptyText={filters.kind ? 'There are no alerts of this kind.' : 'Nothing needs your attention.'}
          onPageChange={(page) => setFilters({ page: String(page) })}
        />
      </div>
    </>
  );
}
