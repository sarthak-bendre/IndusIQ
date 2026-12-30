import { useState } from 'react';
import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { ReceiveDialog } from './dialogs.jsx';
import StockActions from './StockActions.jsx';
import { useWarehouseOptions } from './useWarehouseOptions.js';

const COLUMNS = [
  {
    header: 'Material',
    className: 'min-w-40',
    render: (balance) => (
      <>
        <Link to={`/materials/${balance.material_id}`} className="text-link">
          {balance.material_code}
        </Link>
        <p className="mt-0.5">{balance.material_name}</p>
      </>
    ),
  },
  {
    header: 'Warehouse',
    render: (balance) => (
      <>
        <p>{balance.warehouse_code}</p>
        <p className="text-ink-soft">{balance.warehouse_name}</p>
      </>
    ),
  },
  {
    header: 'In stock',
    isNumber: true,
    render: (balance) => (
      <>
        <p>{formatQuantity(balance.quantity_on_hand, balance.unit)}</p>
        {Number(balance.quantity_reserved) > 0 && (
          <p className="text-sm text-ink-soft">
            {formatQuantity(balance.quantity_reserved, balance.unit)} reserved
          </p>
        )}
      </>
    ),
  },
];
const ACTIONS = {
  header: 'Actions',
  className: 'whitespace-nowrap',
  render: (balance) => <StockActions balance={balance} />,
};

export default function StockPage() {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const [isReceiving, setIsReceiving] = useState(false);
  const balances = useList('/inventory', filters);
  const warehouses = useWarehouseOptions('All warehouses');

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Stock</h1>
        <Can permission="stock.move">
          <Button onClick={() => setIsReceiving(true)}>Receive stock</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1.5fr_1fr]">
        <SearchBox
          label="Search code or name"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField
          label="Warehouse"
          options={warehouses}
          value={filters.warehouse_id ?? ''}
          onChange={(event) => setFilters({ warehouse_id: event.target.value })}
        />
        <FormField
          label="Show"
          options={[
            { value: '', label: 'All' },
            { value: 'true', label: 'In stock' },
            { value: 'false', label: 'Used up' },
          ]}
          value={filters.in_stock ?? ''}
          onChange={(event) => setFilters({ in_stock: event.target.value })}
        />
      </div>
      <DataTable
        label="Stock"
        columns={can('stock.move') ? [...COLUMNS, ACTIONS] : COLUMNS}
        query={balances}
        rowKey={(balance) => `${balance.material_id} ${balance.warehouse_id}`}
        emptyText="No stock here. Change the filters, or receive the first stock."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {isReceiving && <ReceiveDialog onClose={() => setIsReceiving(false)} />}
    </>
  );
}
