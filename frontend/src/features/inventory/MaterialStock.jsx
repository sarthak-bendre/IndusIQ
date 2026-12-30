import { Link } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';
import { CAN_VIEW_PRODUCTION } from '../production/access.js';
import StockActions from './StockActions.jsx';

/** On a material's page: the total, and what each warehouse holds. */
export default function MaterialStock({ material }) {
  const { can } = useAuth();
  const code = encodeURIComponent(material.material_code);
  const { data: stock, error } = useRecord(`/materials/${material.material_id}/stock`);

  return (
    <section>
      <div className="mb-4 flex max-w-prose flex-wrap items-baseline justify-between gap-4">
        <h2 className="wide-heading text-2xl">Stock</h2>
        <div className="flex flex-wrap gap-x-6 gap-y-2">
          {can('requisition.create') && material.is_active && (
            <Link to={`/procurement/requisitions/new?material=${code}`} className="text-link">
              Request more
            </Link>
          )}
          <Link to={`/inventory/movements?search=${code}`} className="text-link">
            See its movements
          </Link>
        </div>
      </div>
      <ErrorMessage>{error?.message}</ErrorMessage>
      {stock && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-2">
            <p className="text-lg font-semibold">
              {formatQuantity(stock.quantity_on_hand, material.unit)} in total
            </p>
            {stock.is_below_safety_stock && (
              <StatusBadge tone="waiting">
                Below the safety stock of {formatQuantity(material.safety_stock, material.unit)}
              </StatusBadge>
            )}
          </div>
          {stock.warehouses.length > 0 && (
            <ul className="max-w-prose divide-y divide-steel border-y border-steel">
              {stock.warehouses.map((balance) => (
                <li
                  key={balance.warehouse_id}
                  className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3"
                >
                  <span className="min-w-28">{balance.warehouse_code}</span>
                  <span className="min-w-24 text-right">
                    {formatQuantity(balance.quantity_on_hand, balance.unit)}
                  </span>
                  {can('stock.move') && <StockActions balance={balance} />}
                </li>
              ))}
            </ul>
          )}
          {stock.reservations.length > 0 && (
            <div className="mt-6 max-w-prose">
              <h3 className="mb-2 font-semibold">Reserved for production</h3>
              <ul>
                {stock.reservations.map((held) => (
                  <li key={`${held.plan_id} ${held.warehouse_code}`} className="py-1">
                    <PlanNumber held={held} />: {formatQuantity(held.quantity, material.unit)} in{' '}
                    {held.warehouse_code}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function PlanNumber({ held }) {
  const { can } = useAuth();
  if (!can(...CAN_VIEW_PRODUCTION)) return held.plan_number;
  return (
    <Link to={`/production/plans/${held.plan_id}`} className="text-link">
      {held.plan_number}
    </Link>
  );
}
