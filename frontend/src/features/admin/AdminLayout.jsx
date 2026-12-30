import { Navigate, Outlet } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Tabs from '../../components/Tabs.jsx';

const TABS = [
  { to: '/admin/users', label: 'Users', permission: 'system.manage' },
  { to: '/admin/roles', label: 'Roles', permission: 'system.manage' },
  { to: '/admin/approval-rules', label: 'Approval rules', permission: 'system.manage' },
  { to: '/admin/settings', label: 'Settings', permission: 'system.manage' },
  { to: '/admin/audit', label: 'Audit log', permission: 'audit.view' },
];

export default function AdminLayout() {
  const { can } = useAuth();
  const tabs = TABS.filter(({ permission }) => can(permission));

  return (
    <>
      <Tabs label="Administration" tabs={tabs} />
      <Outlet />
    </>
  );
}

/** /admin opens the first tab this person may see. The tab's route handles having none. */
export function AdminStart() {
  const { can } = useAuth();
  const first = TABS.find(({ permission }) => can(permission)) ?? TABS[0];
  return <Navigate to={first.to} replace />;
}
