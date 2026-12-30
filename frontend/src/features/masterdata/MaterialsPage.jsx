import { useState } from 'react';
import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, StatusFilter } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatMoney, formatQuantity } from '../../lib/format.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { MaterialDialog } from './dialogs.jsx';
import { useList, useRecord } from '../../lib/records.js';

const COLUMNS = [
  {
    header: 'Code and name',
    render: (material) => (
      <>
        <Link to={`/materials/${material.material_id}`} className="text-link">
          {material.material_code}
        </Link>
        <p className="mt-0.5">{material.material_name}</p>
      </>
    ),
  },
  { header: 'Category', render: (material) => material.category },
  {
    header: 'Safety stock',
    isNumber: true,
    render: (material) => formatQuantity(material.safety_stock, material.unit),
  },
  { header: 'Status', render: (material) => <ActiveBadge isActive={material.is_active} /> },
];
const COST_COLUMN = {
  header: 'Standard cost',
  isNumber: true,
  render: (material) => material.standard_cost && formatMoney(material.standard_cost),
};

export default function MaterialsPage() {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const [isAdding, setIsAdding] = useState(false);
  const materials = useList('/materials', filters);
  const { data: categories = [] } = useRecord('/materials/categories');
  const seesCost = can('material.manage', 'supplier.view_prices', 'spend.view');

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Materials</h1>
        <Can permission="material.manage">
          <Button onClick={() => setIsAdding(true)}>Add material</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
        <SearchBox
          label="Search code or name"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField
          label="Category"
          value={filters.category ?? ''}
          onChange={(event) => setFilters({ category: event.target.value })}
          options={[
            { value: '', label: 'All categories' },
            ...categories.map((value) => ({ value, label: value })),
          ]}
        />
        <StatusFilter
          value={filters.is_active}
          onChange={(value) => setFilters({ is_active: value })}
        />
      </div>
      <DataTable
        label="Materials"
        columns={seesCost ? COLUMNS.toSpliced(2, 0, COST_COLUMN) : COLUMNS}
        query={materials}
        rowKey={(material) => material.material_id}
        emptyText="No materials here. Change the filters, or add one."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {isAdding && <MaterialDialog onClose={() => setIsAdding(false)} />}
    </>
  );
}
