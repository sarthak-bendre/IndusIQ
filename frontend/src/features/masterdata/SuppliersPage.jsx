import { useState } from 'react';
import { Link } from 'react-router';

import Can from '../../auth/Can.jsx';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, StatusFilter } from '../../components/filters.jsx';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { SupplierDialog } from './dialogs.jsx';
import { useList } from '../../lib/records.js';

const COLUMNS = [
  {
    header: 'Name',
    render: (supplier) => (
      <Link to={`/suppliers/${supplier.supplier_id}`} className="text-link">
        {supplier.name}
      </Link>
    ),
  },
  {
    header: 'Contact',
    render: (supplier) => (
      <>
        <p>{supplier.contact_person}</p>
        <p className="text-ink-soft">{supplier.email ?? supplier.phone}</p>
      </>
    ),
  },
  { header: 'Payment terms', render: (supplier) => supplier.payment_terms },
  { header: 'Status', render: (supplier) => <ActiveBadge isActive={supplier.is_active} /> },
];

export default function SuppliersPage() {
  const [filters, setFilters] = useUrlFilters();
  const [isAdding, setIsAdding] = useState(false);
  const suppliers = useList('/suppliers', filters);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Suppliers</h1>
        <Can permission="supplier.manage">
          <Button onClick={() => setIsAdding(true)}>Add supplier</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[3fr_1fr]">
        <SearchBox
          label="Search name, contact or email"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <StatusFilter
          value={filters.is_active}
          onChange={(value) => setFilters({ is_active: value })}
        />
      </div>
      <DataTable
        label="Suppliers"
        columns={COLUMNS}
        query={suppliers}
        rowKey={(supplier) => supplier.supplier_id}
        emptyText="No suppliers here. Change the filters, or add one."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {isAdding && <SupplierDialog onClose={() => setIsAdding(false)} />}
    </>
  );
}
