import { useMutation } from '@tanstack/react-query';
import { useEffect } from 'react';
import { NavLink, Outlet, useLocation, useNavigationType } from 'react-router';

import { useAuth } from '../auth/authContext.js';
import ErrorMessage from '../components/ErrorMessage.jsx';
import { CAN_GET_ALERTS } from '../features/alerts/access.js';
import { useNewAlerts } from '../features/alerts/hooks.js';
import { CAN_VIEW_REPORTS } from '../features/analytics/access.js';
import { CAN_VIEW_MATERIALS, CAN_VIEW_SUPPLIERS } from '../features/masterdata/access.js';
import { CAN_VIEW_ORDERS } from '../features/procurement/access.js';
import { CAN_VIEW_PRODUCTION } from '../features/production/access.js';
import { useRecord } from '../lib/records.js';

// Without permissions, everyone who is signed in may open it.
const LINKS = [
  { to: '/', label: 'Dashboard' },
  { to: '/alerts', label: 'Alerts', permissions: CAN_GET_ALERTS },
  { to: '/assistant', label: 'Assistant', permissions: ['assistant.ask'] },
  { to: '/inventory', label: 'Stock', permissions: ['stock.view'] },
  { to: '/production', label: 'Production', permissions: CAN_VIEW_PRODUCTION },
  { to: '/procurement', label: 'Procurement', permissions: CAN_VIEW_ORDERS },
  { to: '/materials', label: 'Materials', permissions: CAN_VIEW_MATERIALS },
  { to: '/warehouses', label: 'Warehouses', permissions: CAN_VIEW_MATERIALS },
  { to: '/suppliers', label: 'Suppliers', permissions: CAN_VIEW_SUPPLIERS },
  { to: '/analytics', label: 'Reports', permissions: CAN_VIEW_REPORTS },
  { to: '/admin', label: 'Administration', permissions: ['system.manage', 'audit.view'] },
  { to: '/status', label: 'System status', isPublic: true },
];

function linkClass({ isActive }) {
  const state = isActive
    ? 'border-white bg-layout-deep font-semibold text-white'
    : 'border-transparent text-scribe hover:text-white';
  return `block border-b-2 px-4 py-2.5 whitespace-nowrap focus-visible:outline-white md:border-b-0 md:border-l-2 md:px-6 ${state}`;
}

/** The space before it keeps the words apart when they are read aloud. */
function NewCount({ count }) {
  return (
    <>
      {' '}
      <span className="ml-1 rounded-full bg-white px-2 py-0.5 text-sm font-semibold text-layout">
        {count} new
      </span>
    </>
  );
}

export default function AppLayout() {
  const { user, can, logOut } = useAuth();
  const signOut = useMutation({ mutationFn: logOut });
  const { pathname } = useLocation();
  const mayOpen = ({ isPublic, permissions }) => isPublic || (permissions ? can(...permissions) : user);
  const isBackOrForward = useNavigationType() === 'POP';
  const newAlerts = useNewAlerts();
  // The company of the sample data has "(demo)" in its name, so nobody takes its figures for real ones.
  const { data: company } = useRecord('/settings/company', { enabled: Boolean(user), staleTime: Infinity });

  // Saving a long form happens at its end. The next page must still open at its start. With Back and
  // Forward, the browser itself returns to where the person was.
  useEffect(() => {
    if (!isBackOrForward) window.scrollTo(0, 0);
  }, [pathname, isBackOrForward]);

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[15rem_1fr]">
      <header className="flex flex-wrap items-center justify-between bg-layout text-white md:sticky md:top-0 md:h-dvh md:flex-col md:flex-nowrap md:items-stretch md:justify-start">
        <div className="px-4 py-3 md:px-6 md:pt-7 md:pb-8">
          <p className="wide-heading text-xl md:text-2xl">IndusIQ</p>
          {user && company?.company_name && (
            <p className="text-sm break-words text-scribe md:mt-1">{company.company_name}</p>
          )}
        </div>
        <nav aria-label="Main" className="order-last w-full overflow-x-auto md:order-none md:flex-1">
          <ul className="flex md:block">
            {LINKS.filter(mayOpen).map(({ to, label }) => (
              <li key={to}>
                <NavLink to={to} className={linkClass}>
                  {label}
                  {to === '/alerts' && newAlerts > 0 && <NewCount count={newAlerts} />}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex items-center gap-4 px-4 md:block md:border-t md:border-scribe/30 md:px-6 md:py-5">
          {user ? (
            <>
              <NavLink to="/account" className="block focus-visible:outline-white">
                <span className="block font-semibold hover:underline">{user.name}</span>
                <span className="hidden text-sm text-scribe md:block">{user.role_name}</span>
              </NavLink>
              <button
                type="button"
                disabled={signOut.isPending}
                onClick={() => signOut.mutate()}
                className="cursor-pointer text-scribe underline underline-offset-4 hover:text-white focus-visible:outline-white md:mt-3"
              >
                Sign out
              </button>
            </>
          ) : (
            user === null && (
              <NavLink to="/login" className="underline underline-offset-4 focus-visible:outline-white">
                Sign in
              </NavLink>
            )
          )}
        </div>
      </header>
      <main className="min-w-0 px-4 py-8 md:px-12 md:py-14">
        {signOut.isError && (
          <div className="mb-6 max-w-prose">
            <ErrorMessage>You are still signed in. {signOut.error.message}</ErrorMessage>
          </div>
        )}
        <Outlet />
      </main>
    </div>
  );
}
