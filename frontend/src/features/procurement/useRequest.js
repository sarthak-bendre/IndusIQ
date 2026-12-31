import { useLocation, useNavigate } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import { dayBefore, today } from '../../lib/format.js';

/**
 * Gives a function that opens a new requisition, already filled in. Gives null to people who may not
 * write one. request({ justification, start or neededBy, items }): start is the day on which production
 * begins. An item says how much to request, and perhaps from whom and at what price.
 */
export function useRequest() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (!can('requisition.create')) return null;

  return ({ justification, start, neededBy, items }) => {
    // A delivery counts for a plan only if it arrives before the day on which production starts.
    const wantedDay = neededBy ?? dayBefore(start);
    navigate('/procurement/requisitions/new', {
      state: {
        justification,
        needed_by: wantedDay < today() ? today() : wantedDay,
        items: items.map((item) => ({
          material_id: item.material_id,
          material_code: item.material_code,
          material_name: item.material_name,
          unit: item.unit,
          quantity: item.to_request_quantity,
          // The form shows both only to people who may see prices.
          ...(can('supplier.view_prices') &&
            item.supplier_id && {
              preferred_supplier_id: String(item.supplier_id),
              preferred_supplier_name: item.supplier_name,
              estimated_unit_price: item.unit_price,
            }),
        })),
        cancelTo: pathname,
      },
    });
  };
}
