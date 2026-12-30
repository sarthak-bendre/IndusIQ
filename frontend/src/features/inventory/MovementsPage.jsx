import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatChange, formatDateTime, formatQuantity, startOfDay } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';
import { useWarehouseOptions } from './useWarehouseOptions.js';

const TYPES = [
  { value: '', label: 'Everything' },
  { value: 'receipt', label: 'Received' },
  { value: 'issue', label: 'Issued' },
  { value: 'transfer_out', label: 'Transferred out' },
  { value: 'transfer_in', label: 'Transferred in' },
  { value: 'adjustment', label: 'Corrected by counting' },
];

function describe({ movement_type: type, other_warehouse_code: other }) {
  if (type === 'transfer_out') return `Transferred to ${other}`;
  if (type === 'transfer_in') return `Transferred from ${other}`;
  return TYPES.find(({ value }) => value === type).label;
}

/** The document behind a movement. A delivery has a page of its own. */
function Reference({ movement: { reference_type: type, reference_id: number } }) {
  const { can } = useAuth();
  if (type !== 'goods_receipt' || !can(...CAN_VIEW_ORDERS)) return number;
  return (
    <Link to={`/procurement/deliveries?search=${number}`} className="text-link">
      {number}
    </Link>
  );
}

const COLUMNS = [
  {
    header: 'Time',
    className: 'whitespace-nowrap',
    render: (movement) => (
      <>
        <p>{formatDateTime(movement.created_at)}</p>
        <p className="text-ink-soft">{movement.user_name}</p>
      </>
    ),
  },
  {
    header: 'Material',
    className: 'whitespace-nowrap',
    render: (movement) => (
      <Link to={`/materials/${movement.material_id}`} className="text-link">
        {movement.material_code}
      </Link>
    ),
  },
  {
    header: 'Warehouse',
    className: 'whitespace-nowrap',
    render: (movement) => movement.warehouse_code,
  },
  {
    header: 'What and why',
    render: (movement) => (
      <>
        <p>{describe(movement)}</p>
        <p className="text-ink-soft">
          {movement.reason}
          {movement.reference_id && (
            <>
              , <Reference movement={movement} />
            </>
          )}
        </p>
      </>
    ),
  },
  {
    header: 'Change',
    isNumber: true,
    render: (movement) => formatChange(movement.quantity, movement.unit),
  },
  {
    header: 'Stock after',
    isNumber: true,
    render: (movement) => formatQuantity(movement.balance_after, movement.unit),
  },
];

export default function MovementsPage() {
  const [filters, setFilters] = useUrlFilters();
  const warehouses = useWarehouseOptions('All warehouses');
  const movements = useList('/inventory/movements', {
    page: filters.page,
    search: filters.search,
    warehouse_id: filters.warehouse_id,
    movement_type: filters.type,
    created_from: filters.from && startOfDay(filters.from),
    created_before: filters.to && startOfDay(filters.to, 1),
  });
  const bind = (name) => ({
    value: filters[name] ?? '',
    onChange: (event) => setFilters({ [name]: event.target.value }),
  });

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Movements</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        Every change to stock, newest first. Nobody can edit or delete a movement. A mistake is
        corrected with a new one.
      </p>
      <div className="my-6 grid gap-4 sm:grid-cols-6">
        <div className="sm:col-span-2">
          <SearchBox
            label="Search material or document"
            value={filters.search}
            onSearch={(search) => setFilters({ search })}
          />
        </div>
        <div className="sm:col-span-2">
          <FormField label="Warehouse" options={warehouses} {...bind('warehouse_id')} />
        </div>
        <div className="sm:col-span-2">
          <FormField label="Show" options={TYPES} {...bind('type')} />
        </div>
        <div className="sm:col-span-3">
          <FormField label="From" type="date" max={filters.to} {...bind('from')} />
        </div>
        <div className="sm:col-span-3">
          <FormField label="To" type="date" min={filters.from} {...bind('to')} />
        </div>
      </div>
      <DataTable
        label="Movements"
        columns={COLUMNS}
        query={movements}
        rowKey={(movement) => movement.movement_id}
        emptyText="No movements match these filters."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
