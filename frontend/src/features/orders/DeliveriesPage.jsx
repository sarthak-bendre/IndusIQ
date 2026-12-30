import { Link } from 'react-router';

import DataTable from '../../components/DataTable.jsx';
import { SearchBox } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDate, formatQuantity } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { DELIVERY_STATUSES, DeliveryStatus, statusOptions } from './OrderStatus.jsx';

const COLUMNS = [
  {
    header: 'Delivery',
    render: (delivery) => (
      <>
        <Link to={`/procurement/deliveries/${delivery.receipt_id}`} className="text-link">
          {delivery.number}
        </Link>
        {delivery.delivery_note && <p className="mt-0.5">{delivery.delivery_note}</p>}
      </>
    ),
  },
  {
    header: 'Order',
    className: 'min-w-48',
    render: (delivery) => (
      <>
        <Link to={`/procurement/orders/${delivery.po_id}`} className="text-link">
          {delivery.po_number}
        </Link>
        <p className="mt-0.5">{delivery.supplier_name}</p>
      </>
    ),
  },
  { header: 'Arrived', className: 'whitespace-nowrap', render: (delivery) => formatDate(delivery.received_on) },
  {
    header: 'What arrived',
    className: 'whitespace-nowrap',
    render: ({ items }) =>
      items.map((item) => (
        <p key={item.receipt_item_id}>
          {item.material_code}, {formatQuantity(item.quantity, item.unit)}
        </p>
      )),
  },
  {
    header: 'Status',
    className: 'whitespace-nowrap',
    render: (delivery) => <DeliveryStatus delivery={delivery} />,
  },
];

export default function DeliveriesPage() {
  const [filters, setFilters] = useUrlFilters();
  const deliveries = useList('/procurement/receipts', filters);

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Deliveries</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        What arrived for an order. It is added to stock when it is inspected.
      </p>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1fr]">
        <SearchBox
          label="Search delivery, order, supplier or material"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField
          label="Status"
          options={statusOptions(DELIVERY_STATUSES)}
          value={filters.status ?? ''}
          onChange={(event) => setFilters({ status: event.target.value })}
        />
      </div>
      <DataTable
        label="Deliveries"
        columns={COLUMNS}
        query={deliveries}
        rowKey={(delivery) => delivery.receipt_id}
        emptyText="No deliveries here. Record one on the page of its order."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
