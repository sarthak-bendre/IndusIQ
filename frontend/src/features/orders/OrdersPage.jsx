import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import DataTable from '../../components/DataTable.jsx';
import { SearchBox, statusOptions } from '../../components/filters.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDate, formatMoney } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import { CAN_SEE_VALUE } from '../procurement/access.js';
import MaterialCodes from '../procurement/MaterialCodes.jsx';
import { ORDER_STATUSES, OrderStatus } from './OrderStatus.jsx';

const COLUMNS = [
  {
    header: 'Order',
    className: 'min-w-48',
    render: (order) => (
      <>
        <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
          {order.number}
        </Link>
        <p className="mt-0.5">{order.supplier_name}</p>
      </>
    ),
  },
  {
    header: 'Materials',
    className: 'whitespace-nowrap',
    render: ({ materials }) => <MaterialCodes codes={materials} />,
  },
  {
    header: 'Expected',
    className: 'whitespace-nowrap',
    render: (order) => formatDate(order.expected_date),
  },
];
const [ALL, ...EACH] = statusOptions(ORDER_STATUSES);
const STATUSES = [ALL, { value: 'open', label: 'Something is still to come' }, ...EACH];
const VALUE = { header: 'Value', isNumber: true, render: ({ total_value: value }) => formatMoney(value) };
const STATUS = {
  header: 'Status',
  className: 'whitespace-nowrap',
  render: (order) => <OrderStatus order={order} />,
};

export default function OrdersPage() {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const orders = useList('/procurement/purchase-orders', filters);
  const bind = (name) => ({
    value: filters[name] ?? '',
    onChange: (event) => setFilters({ [name]: event.target.value }),
  });

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Orders</h1>
      <Can permission="purchase_order.manage">
        <p className="mt-3 max-w-prose text-ink-soft">
          An order starts from an approved requisition. Open one and choose Create order.
        </p>
      </Can>
      <div className="my-6 grid gap-4 sm:grid-cols-[2fr_1.3fr_1fr]">
        <SearchBox
          label="Search number, supplier or material"
          value={filters.search}
          onSearch={(search) => setFilters({ search })}
        />
        <FormField label="Status" options={STATUSES} {...bind('status')} />
        <FormField
          label="Delivery date"
          options={[
            { value: '', label: 'Any' },
            { value: 'true', label: 'Late' },
          ]}
          {...bind('late')}
        />
      </div>
      <DataTable
        label="Orders"
        columns={[...COLUMNS, can(...CAN_SEE_VALUE) && VALUE, STATUS].filter(Boolean)}
        query={orders}
        rowKey={(order) => order.po_id}
        emptyText="No orders here. Change the filters to see others."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
