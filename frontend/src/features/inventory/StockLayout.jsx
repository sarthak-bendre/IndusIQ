import { Outlet } from 'react-router';

import Tabs from '../../components/Tabs.jsx';

const TABS = [
  { to: '/inventory', label: 'Stock' },
  { to: '/inventory/reorder', label: 'To reorder' },
  { to: '/inventory/movements', label: 'Movements' },
];

export default function StockLayout() {
  return (
    <>
      <Tabs label="Stock" tabs={TABS} />
      <Outlet />
    </>
  );
}
