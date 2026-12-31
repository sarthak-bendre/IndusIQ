import { Link } from 'react-router';

import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDate, formatMoney, formatPercent, formatQuantity, oneUnit } from '../../lib/format.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';

/** Delivered goods, line by line. Some roles see values but no prices, and may not open the documents. */
export function goodsColumns(can, { withSupplier }) {
  const canOpen = can(...CAN_VIEW_ORDERS);
  const seesPrices = can('supplier.view_prices');
  const document = (path, number) =>
    canOpen ? (
      <Link to={`/procurement/${path}`} className="text-link">
        {number}
      </Link>
    ) : (
      number
    );

  return [
    {
      header: 'Arrived',
      className: 'whitespace-nowrap',
      render: (line) => (
        <>
          <p>{formatDate(line.received_on)}</p>
          <p className="text-sm">{document(`deliveries/${line.receipt_id}`, line.receipt_number)}</p>
        </>
      ),
    },
    {
      header: 'Order',
      className: withSupplier ? 'min-w-44' : 'whitespace-nowrap',
      render: (line) => (
        <>
          <p>{document(`orders/${line.po_id}`, line.po_number)}</p>
          {withSupplier && <p className="mt-0.5">{line.supplier_name}</p>}
        </>
      ),
    },
    {
      header: 'Material',
      className: 'min-w-44',
      render: (line) => (
        <>
          <MaterialName item={line} />
          {line.reason && (
            <div className="mt-1 text-sm">
              <StatusBadge tone="bad">
                {line.rejected_quantity === null
                  ? `Rejected: ${line.reason}`
                  : `${formatQuantity(line.rejected_quantity, line.unit)} rejected: ${line.reason}`}
              </StatusBadge>
            </div>
          )}
        </>
      ),
    },
    {
      header: 'Accepted',
      isNumber: true,
      render: (line) =>
        line.accepted_quantity === null
          ? formatPercent(line.accepted_percent)
          : formatQuantity(line.accepted_quantity, line.unit),
    },
    seesPrices && {
      header: 'Price',
      isNumber: true,
      render: (line) => `${formatMoney(line.unit_price)} per ${oneUnit(line.unit)}`,
    },
    {
      header: 'Value',
      isNumber: true,
      render: (line) => (
        <>
          <p>{formatMoney(line.spend)}</p>
          {seesPrices && (
            <p className="text-sm text-ink-soft">{comparedWithStandard(line.price_variance)}</p>
          )}
        </>
      ),
    },
  ].filter(Boolean);
}

function comparedWithStandard(variance) {
  if (variance === null) return 'No standard cost';
  const amount = Number(variance);
  if (amount === 0) return 'At standard cost';
  return `${formatMoney(Math.abs(amount))} ${amount > 0 ? 'above' : 'below'} standard cost`;
}
