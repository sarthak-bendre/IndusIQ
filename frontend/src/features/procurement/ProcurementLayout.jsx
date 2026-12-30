import { Navigate, Outlet } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Tabs from '../../components/Tabs.jsx';
import { useList } from '../../lib/records.js';
import { CAN_APPROVE, CAN_VIEW_REQUISITIONS } from './access.js';

export default function ProcurementLayout() {
  const { can } = useAuth();
  const canApprove = can(...CAN_APPROVE);
  const toApprove = useList(
    '/procurement/requisitions',
    { waiting_for_me: true, page_size: 1 },
    { enabled: canApprove },
  );
  const toInspect = useList(
    '/procurement/receipts',
    { status: 'pending_inspection', page_size: 1 },
    { enabled: can('stock.move') },
  );
  const tabs = [
    can(...CAN_VIEW_REQUISITIONS) && { to: '/procurement/requisitions', label: 'Requisitions', end: false },
    canApprove && { to: '/procurement/approvals', label: withCount('To approve', toApprove) },
    { to: '/procurement/orders', label: 'Orders', end: false },
    { to: '/procurement/deliveries', label: withCount('Deliveries', toInspect), end: false },
  ].filter(Boolean);

  return (
    <>
      <Tabs label="Procurement" tabs={tabs} />
      <Outlet />
    </>
  );
}

const withCount = (label, { data }) => (data?.total ? `${label} (${data.total})` : label);

/** /procurement opens where this person's work is. */
export function ProcurementStart() {
  const { can } = useAuth();
  let page = 'orders';
  if (can(...CAN_VIEW_REQUISITIONS)) page = 'requisitions';
  if (can(...CAN_APPROVE)) page = 'approvals';
  return <Navigate to={`/procurement/${page}`} replace />;
}
