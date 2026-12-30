import ActiveBadge from '../../components/ActiveBadge.jsx';
import { formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';

/** Price and terms, shown both on a supplier's page and on a material's page. */
export function offerColumns({ seesPrice }) {
  return [
    seesPrice && {
      header: 'Price',
      isNumber: true,
      render: (offer) => offer.unit_price && `${formatMoney(offer.unit_price)} per ${oneUnit(offer.unit)}`,
    },
    {
      header: 'Lead time',
      isNumber: true,
      render: ({ lead_time_days: days }) => `${days} ${days === 1 ? 'day' : 'days'}`,
    },
    {
      header: 'Minimum order',
      isNumber: true,
      render: (offer) => formatQuantity(offer.min_order_quantity, offer.unit),
    },
    {
      header: 'Pack size',
      isNumber: true,
      render: (offer) => formatQuantity(offer.pack_size, offer.unit),
    },
    { header: 'Status', render: (offer) => <ActiveBadge isActive={offer.is_active} /> },
  ].filter(Boolean);
}
