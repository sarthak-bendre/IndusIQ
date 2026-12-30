import { Navigate, Outlet } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Tabs from '../../components/Tabs.jsx';
import { useList } from '../../lib/records.js';
import { CAN_APPROVE } from './access.js';

export default function ProcurementLayout() {
  const { can } = useAuth();
  const canApprove = can(...CAN_APPROVE);
  const { data } = useList(
    '/procurement/requisitions',
    { waiting_for_me: true, page_size: 1 },
    { enabled: canApprove },
  );
  const tabs = [{ to: '/procurement/requisitions', label: 'Requisitions', end: false }];
  if (canApprove) {
    tabs.push({ to: '/procurement/approvals', label: data?.total ? `To approve (${data.total})` : 'To approve' });
  }

  return (
    <>
      <Tabs label="Procurement" tabs={tabs} />
      <Outlet />
    </>
  );
}

/** /procurement opens where this person's work is. */
export function ProcurementStart() {
  const { can } = useAuth();
  const page = can(...CAN_APPROVE) ? 'approvals' : 'requisitions';
  return <Navigate to={`/procurement/${page}`} replace />;
}
