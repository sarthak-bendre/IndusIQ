import { Navigate, NavLink, Outlet } from 'react-router';

import { useAuth } from '../../auth/authContext.js';

const TABS = [
  { to: '/admin/users', label: 'Users', permission: 'system.manage' },
  { to: '/admin/roles', label: 'Roles', permission: 'system.manage' },
  { to: '/admin/audit', label: 'Audit log', permission: 'audit.view' },
];

function tabClass({ isActive }) {
  const state = isActive ? 'border-layout font-semibold' : 'border-transparent text-ink-soft hover:text-ink';
  return `block border-b-3 py-2 ${state}`;
}

export default function AdminLayout() {
  const { can } = useAuth();
  const tabs = TABS.filter(({ permission }) => can(permission));

  return (
    <>
      {tabs.length > 0 && (
        <nav aria-label="Administration" className="mb-8 border-b border-steel">
          <ul className="-mb-px flex gap-7">
            {tabs.map(({ to, label }) => (
              <li key={to}>
                <NavLink to={to} className={tabClass}>
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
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
