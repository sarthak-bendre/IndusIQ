import { Navigate, Route, Routes } from 'react-router';

import LoginPage from './auth/LoginPage.jsx';
import ProtectedRoute from './auth/ProtectedRoute.jsx';
import NotFoundPage from './components/NotFoundPage.jsx';
import AccountPage from './features/account/AccountPage.jsx';
import AdminLayout, { AdminStart } from './features/admin/AdminLayout.jsx';
import AuditLogPage from './features/admin/AuditLogPage.jsx';
import RolesPage from './features/admin/RolesPage.jsx';
import UsersPage from './features/admin/UsersPage.jsx';
import SystemStatusPage from './features/system/SystemStatusPage.jsx';
import AppLayout from './layouts/AppLayout.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="login" element={<LoginPage />} />
      <Route element={<AppLayout />}>
        {/* Open without a login, because it explains why logging in may not work. */}
        <Route path="status" element={<SystemStatusPage />} />

        <Route element={<ProtectedRoute />}>
          {/* The dashboard takes over "/" in Phase 8. */}
          <Route index element={<Navigate to="/account" replace />} />
          <Route path="account" element={<AccountPage />} />
          <Route path="admin" element={<AdminLayout />}>
            <Route index element={<AdminStart />} />
            <Route element={<ProtectedRoute permission="system.manage" />}>
              <Route path="users" element={<UsersPage />} />
              <Route path="roles" element={<RolesPage />} />
            </Route>
            <Route element={<ProtectedRoute permission="audit.view" />}>
              <Route path="audit" element={<AuditLogPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
