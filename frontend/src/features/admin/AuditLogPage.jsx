import DataTable from '../../components/DataTable.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDateTime, startOfDay } from '../../lib/format.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { describeChanges, describeEntry } from './describeEntry.js';
import { useAuditLog } from './hooks.js';

const TYPES = [
  { value: '', label: 'Everything' },
  { value: 'login', label: 'Sign-ins' },
  { value: 'user', label: 'Users' },
  { value: 'role', label: 'Roles' },
  { value: 'stock', label: 'Stock' },
  { value: 'product', label: 'Products' },
  { value: 'bom', label: 'BOMs' },
  { value: 'production_plan', label: 'Production plans' },
  { value: 'requisition', label: 'Requisitions' },
  { value: 'quotation', label: 'Quotations' },
  { value: 'purchase_order', label: 'Orders' },
  { value: 'goods_receipt', label: 'Deliveries' },
  { value: 'approval_rules', label: 'Approval rules' },
  { value: 'settings', label: 'Settings' },
  { value: 'material', label: 'Materials' },
  { value: 'warehouse', label: 'Warehouses' },
  { value: 'supplier', label: 'Suppliers' },
  { value: 'supplier_material', label: 'Supplier prices and terms' },
  { value: 'assistant', label: 'Questions to the assistant' },
  { value: 'permission', label: 'Refused requests' },
];

const COLUMNS = [
  {
    header: 'Time',
    render: (entry) => formatDateTime(entry.created_at),
    className: 'whitespace-nowrap',
  },
  { header: 'Who', render: (entry) => entry.user_name ?? 'Not signed in', className: 'whitespace-nowrap' },
  { header: 'What', render: describeEntry },
  {
    header: 'Details',
    className: 'text-ink-soft',
    render: (entry) => describeChanges(entry).map((change) => <p key={change}>{change}</p>),
  },
];

export default function AuditLogPage() {
  const [filters, setFilters] = useUrlFilters();
  const entries = useAuditLog({
    page: filters.page,
    entity_type: filters.type,
    created_from: filters.from && startOfDay(filters.from),
    created_before: filters.to && startOfDay(filters.to, 1),
  });
  const bind = (name) => ({
    value: filters[name] ?? '',
    onChange: (event) => setFilters({ [name]: event.target.value }),
  });

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Audit log</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        A permanent record, newest first. Nobody can change or delete entries in IndusIQ.
      </p>
      <div className="my-6 grid gap-4 sm:grid-cols-3">
        <FormField label="Show" options={TYPES} {...bind('type')} />
        <FormField label="From" type="date" max={filters.to} {...bind('from')} />
        <FormField label="To" type="date" min={filters.from} {...bind('to')} />
      </div>
      <DataTable
        label="Audit log"
        columns={COLUMNS}
        query={entries}
        rowKey={(entry) => entry.audit_id}
        emptyText="Nothing was recorded for these filters."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
