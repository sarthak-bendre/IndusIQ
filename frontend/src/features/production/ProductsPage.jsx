import { useState } from 'react';
import { Link } from 'react-router';

import Can from '../../auth/Can.jsx';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, StatusFilter } from '../../components/filters.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import ProductDialog from './ProductDialog.jsx';

const COLUMNS = [
  {
    header: 'Code and name',
    render: (product) => (
      <>
        <Link to={`/production/products/${product.product_id}`} className="text-link">
          {product.product_code}
        </Link>
        <p className="mt-0.5">{product.product_name}</p>
      </>
    ),
  },
  {
    header: 'BOM today',
    className: 'whitespace-nowrap',
    render: ({ product_id: id, current_bom_id: bomId, current_bom_version: version }) =>
      bomId ? (
        <Link to={`/production/products/${id}/boms/${bomId}`} className="text-link">
          Version {version}
        </Link>
      ) : (
        <StatusBadge tone="waiting">None</StatusBadge>
      ),
  },
  { header: 'Status', render: (product) => <ActiveBadge isActive={product.is_active} /> },
];

export default function ProductsPage() {
  const [filters, setFilters] = useUrlFilters();
  const [isAdding, setIsAdding] = useState(false);
  const products = useList('/products', filters);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">Products</h1>
        <Can permission="production.manage">
          <Button onClick={() => setIsAdding(true)}>Add product</Button>
        </Can>
      </div>
      <div className="my-6 grid gap-4 sm:grid-cols-[3fr_1fr]">
        <SearchBox
          label="Search code or name"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <StatusFilter value={filters.is_active} onChange={(value) => setFilters({ is_active: value })} />
      </div>
      <DataTable
        label="Products"
        columns={COLUMNS}
        query={products}
        rowKey={(product) => product.product_id}
        emptyText="No products here. Change the filters, or add one."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {isAdding && <ProductDialog onClose={() => setIsAdding(false)} />}
    </>
  );
}
