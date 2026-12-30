import { Navigate, Route, Routes } from 'react-router';

import LoginPage from './auth/LoginPage.jsx';
import ProtectedRoute from './auth/ProtectedRoute.jsx';
import NotFoundPage from './components/NotFoundPage.jsx';
import AccountPage from './features/account/AccountPage.jsx';
import AdminLayout, { AdminStart } from './features/admin/AdminLayout.jsx';
import AuditLogPage from './features/admin/AuditLogPage.jsx';
import RolesPage from './features/admin/RolesPage.jsx';
import UsersPage from './features/admin/UsersPage.jsx';
import ApprovalRulesPage from './features/admin/ApprovalRulesPage.jsx';
import MovementsPage from './features/inventory/MovementsPage.jsx';
import StockLayout from './features/inventory/StockLayout.jsx';
import StockPage from './features/inventory/StockPage.jsx';
import { CAN_VIEW_MATERIALS, CAN_VIEW_SUPPLIERS } from './features/masterdata/access.js';
import MaterialPage from './features/masterdata/MaterialPage.jsx';
import MaterialsPage from './features/masterdata/MaterialsPage.jsx';
import SupplierPage from './features/masterdata/SupplierPage.jsx';
import SuppliersPage from './features/masterdata/SuppliersPage.jsx';
import WarehousesPage from './features/masterdata/WarehousesPage.jsx';
import { CAN_APPROVE, CAN_VIEW_REQUISITIONS } from './features/procurement/access.js';
import ProcurementLayout, { ProcurementStart } from './features/procurement/ProcurementLayout.jsx';
import {
  EditRequisitionPage,
  NewRequisitionPage,
} from './features/procurement/RequisitionFormPages.jsx';
import RequisitionPage from './features/procurement/RequisitionPage.jsx';
import RequisitionsPage, { ApprovalsPage } from './features/procurement/RequisitionsPage.jsx';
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
          <Route element={<ProtectedRoute anyOf={['stock.view']} />}>
            <Route path="inventory" element={<StockLayout />}>
              <Route index element={<StockPage />} />
              <Route path="movements" element={<MovementsPage />} />
            </Route>
          </Route>
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_REQUISITIONS} />}>
            <Route path="procurement" element={<ProcurementLayout />}>
              <Route index element={<ProcurementStart />} />
              <Route path="requisitions" element={<RequisitionsPage />} />
              <Route path="requisitions/:requisitionId" element={<RequisitionPage />} />
              <Route element={<ProtectedRoute anyOf={['requisition.create']} />}>
                <Route path="requisitions/new" element={<NewRequisitionPage />} />
                <Route path="requisitions/:requisitionId/edit" element={<EditRequisitionPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={CAN_APPROVE} />}>
                <Route path="approvals" element={<ApprovalsPage />} />
              </Route>
            </Route>
          </Route>
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_MATERIALS} />}>
            <Route path="materials" element={<MaterialsPage />} />
            <Route path="materials/:materialId" element={<MaterialPage />} />
            <Route path="warehouses" element={<WarehousesPage />} />
          </Route>
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_SUPPLIERS} />}>
            <Route path="suppliers" element={<SuppliersPage />} />
            <Route path="suppliers/:supplierId" element={<SupplierPage />} />
          </Route>
          <Route path="admin" element={<AdminLayout />}>
            <Route index element={<AdminStart />} />
            <Route element={<ProtectedRoute anyOf={['system.manage']} />}>
              <Route path="users" element={<UsersPage />} />
              <Route path="roles" element={<RolesPage />} />
              <Route path="approval-rules" element={<ApprovalRulesPage />} />
            </Route>
            <Route element={<ProtectedRoute anyOf={['audit.view']} />}>
              <Route path="audit" element={<AuditLogPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
