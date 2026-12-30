import { useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, StatusFilter } from '../../components/filters.jsx';
import RowActions from '../../components/RowActions.jsx';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { RecordActiveDialog, WarehouseDialog } from './dialogs.jsx';
import { useList } from '../../lib/records.js';

export default function WarehousesPage() {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const [dialog, setDialog] = useState(null);
  const warehouses = useList('/warehouses', filters);
  const open = (name, warehouse) => setDialog({ name, warehouse });
  const close = () => setDialog(null);

  const columns = [
    {
      header: 'Code and name',
      render: (warehouse) => (
        <>
          <p className="font-semibold">{warehouse.warehouse_code}</p>
          <p className="mt-0.5">{warehouse.warehouse_name}</p>
        </>
      ),
    },
    { header: 'Location', render: (warehouse) => warehouse.location },
    { header: 'Status', render: (warehouse) => <ActiveBadge isActive={warehouse.is_active} /> },
    can('material.manage') && {
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (warehouse) => (
        <RowActions
          name={warehouse.warehouse_code}
          actions={{
            Edit: () => open('edit', warehouse),
            [warehouse.is_active ? 'Deactivate' : 'Activate']: () => open('active', warehouse),
          }}
        />
      ),
    },
  ].filter(Boolean);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Warehouses</h1>
        <Can permission="material.manage">
          <Button onClick={() => open('edit')}>Add warehouse</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[3fr_1fr]">
        <SearchBox
          label="Search code, name or location"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <StatusFilter
          value={filters.is_active}
          onChange={(value) => setFilters({ is_active: value })}
        />
      </div>
      <DataTable
        label="Warehouses"
        columns={columns}
        query={warehouses}
        rowKey={(warehouse) => warehouse.warehouse_id}
        emptyText="No warehouses here. Change the filters, or add one."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {dialog?.name === 'edit' && <WarehouseDialog warehouse={dialog.warehouse} onClose={close} />}
      {dialog?.name === 'active' && (
        <RecordActiveDialog
          name={dialog.warehouse.warehouse_code}
          path={`/warehouses/${dialog.warehouse.warehouse_id}`}
          isActive={dialog.warehouse.is_active}
          onClose={close}
        />
      )}
    </>
  );
}
