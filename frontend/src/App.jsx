import { Navigate, Route, Routes } from 'react-router';

import NotFoundPage from './components/NotFoundPage.jsx';
import SystemStatusPage from './features/system/SystemStatusPage.jsx';
import AppLayout from './layouts/AppLayout.jsx';

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        {/* The dashboard takes over "/" in Phase 8. */}
        <Route index element={<Navigate to="/status" replace />} />
        <Route path="status" element={<SystemStatusPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
