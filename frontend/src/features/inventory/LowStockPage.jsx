import DataTable from '../../components/DataTable.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import MaterialName from '../masterdata/MaterialName.jsx';

const quantity = (header, name) => ({
  header,
  isNumber: true,
  render: (item) => formatQuantity(item[name], item.unit),
});

const COLUMNS = [
  { header: 'Material', className: 'min-w-44', render: (item) => <MaterialName item={item} /> },
  quantity('In stock', 'quantity_on_hand'),
  quantity('Reserved', 'quantity_reserved'),
  quantity('Free', 'quantity_available'),
  quantity('Low at', 'low_stock_level'),
];

export default function LowStockPage() {
  const [filters, setFilters] = useUrlFilters();
  const materials = useList('/inventory/low', filters);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Low stock</h1>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        Materials whose free stock is down to their reorder level or, without one, to their safety stock.
        Free is what is in stock and not reserved for a production plan. The emptiest come first.
      </p>
      <DataTable
        label="Low stock"
        columns={COLUMNS}
        query={materials}
        rowKey={(item) => item.material_id}
        emptyText="Nothing is low. Every material is above its level."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
