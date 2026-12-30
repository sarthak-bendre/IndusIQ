import { Navigate, Outlet } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Tabs from '../../components/Tabs.jsx';
import { useList } from '../../lib/records.js';

export default function ProductionLayout() {
  const { can } = useAuth();
  const seesShortages = can('shortage.view');
  const { data } = useList('/production/shortages', { page_size: 1 }, { enabled: seesShortages });
  const tabs = [
    { to: '/production/plans', label: 'Plans', end: false },
    seesShortages && {
      to: '/production/shortages',
      label: data?.total ? `Shortages (${data.total})` : 'Shortages',
    },
    { to: '/production/products', label: 'Products', end: false },
  ].filter(Boolean);

  return (
    <>
      <Tabs label="Production" tabs={tabs} />
      <Outlet />
    </>
  );
}

/** /production opens where this person's work is. */
export function ProductionStart() {
  const { can } = useAuth();
  const isBuyer = can('shortage.view') && !can('production.manage');
  return <Navigate to={isBuyer ? '/production/shortages' : '/production/plans'} replace />;
}
