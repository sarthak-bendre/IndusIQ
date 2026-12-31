import { Navigate, Outlet, useLocation } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Tabs from '../../components/Tabs.jsx';
import {
  CAN_VIEW_IDLE_STOCK,
  CAN_VIEW_PRICE_INCREASES,
  CAN_VIEW_SCORES,
  CAN_VIEW_SPEND,
} from './access.js';

const TABS = [
  { to: '/analytics/stock', label: 'Stock value', permissions: CAN_VIEW_SPEND },
  { to: '/analytics/idle-stock', label: 'Slow and excess', permissions: CAN_VIEW_IDLE_STOCK },
  { to: '/analytics/spending', label: 'Spending', permissions: CAN_VIEW_SPEND },
  { to: '/analytics/prices', label: 'Price increases', permissions: CAN_VIEW_PRICE_INCREASES },
  { to: '/analytics/suppliers', label: 'Supplier scores', permissions: CAN_VIEW_SCORES, end: false },
];

export default function AnalyticsLayout() {
  const { can } = useAuth();
  const chosen = new URLSearchParams(useLocation().search);
  // Someone who compares reports wants the same dates in all of them.
  const dates = new URLSearchParams([...chosen].filter(([name]) => name === 'from' || name === 'to'));
  const tabs = TABS.filter(({ permissions }) => can(...permissions)).map((tab) => ({
    ...tab,
    to: dates.size > 0 ? `${tab.to}?${dates}` : tab.to,
  }));

  return (
    <>
      <Tabs label="Reports" tabs={tabs} />
      <Outlet />
    </>
  );
}

/** /analytics opens the first report this person may see. */
export function AnalyticsStart() {
  const { can } = useAuth();
  const first = TABS.find(({ permissions }) => can(...permissions));
  return <Navigate to={first.to} replace />;
}
