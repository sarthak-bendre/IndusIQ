import { Route, Routes } from 'react-router';

import LoginPage from './auth/LoginPage.jsx';
import ProtectedRoute from './auth/ProtectedRoute.jsx';
import NotFoundPage from './components/NotFoundPage.jsx';
import AccountPage from './features/account/AccountPage.jsx';
import AdminLayout, { AdminStart } from './features/admin/AdminLayout.jsx';
import AuditLogPage from './features/admin/AuditLogPage.jsx';
import RolesPage from './features/admin/RolesPage.jsx';
import SettingsPage from './features/admin/SettingsPage.jsx';
import UsersPage from './features/admin/UsersPage.jsx';
import ApprovalRulesPage from './features/admin/ApprovalRulesPage.jsx';
import { CAN_GET_ALERTS } from './features/alerts/access.js';
import AlertsPage from './features/alerts/AlertsPage.jsx';
import {
  CAN_VIEW_IDLE_STOCK,
  CAN_VIEW_PRICE_INCREASES,
  CAN_VIEW_REPORTS,
  CAN_VIEW_SCORES,
  CAN_VIEW_SPEND,
} from './features/analytics/access.js';
import AnalyticsLayout, { AnalyticsStart } from './features/analytics/AnalyticsLayout.jsx';
import DashboardPage from './features/analytics/DashboardPage.jsx';
import IdleStockPage from './features/analytics/IdleStockPage.jsx';
import PriceIncreasesPage from './features/analytics/PriceIncreasesPage.jsx';
import ScorecardPage from './features/analytics/ScorecardPage.jsx';
import ScoresPage from './features/analytics/ScoresPage.jsx';
import SpendingPage from './features/analytics/SpendingPage.jsx';
import StockReportPage from './features/analytics/StockReportPage.jsx';
import AssistantPage from './features/assistant/AssistantPage.jsx';
import MovementsPage from './features/inventory/MovementsPage.jsx';
import ReorderPage from './features/inventory/ReorderPage.jsx';
import StockLayout from './features/inventory/StockLayout.jsx';
import StockPage from './features/inventory/StockPage.jsx';
import { CAN_VIEW_MATERIALS, CAN_VIEW_SUPPLIERS } from './features/masterdata/access.js';
import MaterialPage from './features/masterdata/MaterialPage.jsx';
import MaterialsPage from './features/masterdata/MaterialsPage.jsx';
import SupplierPage from './features/masterdata/SupplierPage.jsx';
import SuppliersPage from './features/masterdata/SuppliersPage.jsx';
import WarehousesPage from './features/masterdata/WarehousesPage.jsx';
import DeliveriesPage from './features/orders/DeliveriesPage.jsx';
import DeliveryPage from './features/orders/DeliveryPage.jsx';
import { EditOrderPage, NewOrderPage } from './features/orders/OrderFormPages.jsx';
import OrderPage from './features/orders/OrderPage.jsx';
import OrdersPage from './features/orders/OrdersPage.jsx';
import PrintOrderPage from './features/orders/PrintOrderPage.jsx';
import ReceivePage from './features/orders/ReceivePage.jsx';
import { CAN_APPROVE, CAN_VIEW_ORDERS, CAN_VIEW_REQUISITIONS } from './features/procurement/access.js';
import ProcurementLayout, { ProcurementStart } from './features/procurement/ProcurementLayout.jsx';
import {
  EditRequisitionPage,
  NewRequisitionPage,
} from './features/procurement/RequisitionFormPages.jsx';
import RequisitionPage from './features/procurement/RequisitionPage.jsx';
import RequisitionsPage, { ApprovalsPage } from './features/procurement/RequisitionsPage.jsx';
import { CAN_VIEW_PRODUCTION } from './features/production/access.js';
import { EditBomPage, NewBomPage } from './features/production/BomFormPages.jsx';
import BomPage from './features/production/BomPage.jsx';
import IssuePage from './features/production/IssuePage.jsx';
import { EditPlanPage, NewPlanPage } from './features/production/PlanFormPages.jsx';
import PlanPage from './features/production/PlanPage.jsx';
import PlansPage from './features/production/PlansPage.jsx';
import ProductionLayout, { ProductionStart } from './features/production/ProductionLayout.jsx';
import ProductPage from './features/production/ProductPage.jsx';
import ProductsPage from './features/production/ProductsPage.jsx';
import ShortagesPage from './features/production/ShortagesPage.jsx';
import SystemStatusPage from './features/system/SystemStatusPage.jsx';
import AppLayout from './layouts/AppLayout.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="login" element={<LoginPage />} />
      <Route element={<ProtectedRoute anyOf={['supplier.view_prices']} />}>
        <Route path="procurement/orders/:orderId/print" element={<PrintOrderPage />} />
      </Route>
      <Route element={<AppLayout />}>
        {/* Open without a login, because it explains why logging in may not work. */}
        <Route path="status" element={<SystemStatusPage />} />

        <Route element={<ProtectedRoute />}>
          <Route index element={<DashboardPage />} />
          <Route path="account" element={<AccountPage />} />
          <Route element={<ProtectedRoute anyOf={CAN_GET_ALERTS} />}>
            <Route path="alerts" element={<AlertsPage />} />
          </Route>
          <Route element={<ProtectedRoute anyOf={['assistant.ask']} />}>
            <Route path="assistant" element={<AssistantPage />} />
          </Route>
          <Route element={<ProtectedRoute anyOf={['stock.view']} />}>
            <Route path="inventory" element={<StockLayout />}>
              <Route index element={<StockPage />} />
              <Route path="reorder" element={<ReorderPage />} />
              <Route path="movements" element={<MovementsPage />} />
            </Route>
          </Route>
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_PRODUCTION} />}>
            <Route path="production" element={<ProductionLayout />}>
              <Route index element={<ProductionStart />} />
              <Route path="plans" element={<PlansPage />} />
              <Route path="plans/:planId" element={<PlanPage />} />
              <Route path="products" element={<ProductsPage />} />
              <Route path="products/:productId" element={<ProductPage />} />
              <Route path="products/:productId/boms/:bomId" element={<BomPage />} />
              <Route element={<ProtectedRoute anyOf={['shortage.view']} />}>
                <Route path="shortages" element={<ShortagesPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={['production.manage']} />}>
                <Route path="plans/new" element={<NewPlanPage />} />
                <Route path="plans/:planId/edit" element={<EditPlanPage />} />
                <Route path="products/:productId/boms/new" element={<NewBomPage />} />
                <Route path="products/:productId/boms/:bomId/edit" element={<EditBomPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={['stock.move']} />}>
                <Route path="plans/:planId/issue" element={<IssuePage />} />
              </Route>
            </Route>
          </Route>
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_ORDERS} />}>
            <Route path="procurement" element={<ProcurementLayout />}>
              <Route index element={<ProcurementStart />} />
              <Route path="orders" element={<OrdersPage />} />
              <Route path="orders/:orderId" element={<OrderPage />} />
              <Route path="deliveries" element={<DeliveriesPage />} />
              <Route path="deliveries/:deliveryId" element={<DeliveryPage />} />
              <Route element={<ProtectedRoute anyOf={['purchase_order.manage']} />}>
                <Route path="orders/new" element={<NewOrderPage />} />
                <Route path="orders/:orderId/edit" element={<EditOrderPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={['stock.move']} />}>
                <Route path="orders/:orderId/receive" element={<ReceivePage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={CAN_VIEW_REQUISITIONS} />}>
                <Route path="requisitions" element={<RequisitionsPage />} />
                <Route path="requisitions/:requisitionId" element={<RequisitionPage />} />
              </Route>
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
          <Route element={<ProtectedRoute anyOf={CAN_VIEW_REPORTS} />}>
            <Route path="analytics" element={<AnalyticsLayout />}>
              <Route index element={<AnalyticsStart />} />
              <Route element={<ProtectedRoute anyOf={CAN_VIEW_SPEND} />}>
                <Route path="stock" element={<StockReportPage />} />
                <Route path="spending" element={<SpendingPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={CAN_VIEW_IDLE_STOCK} />}>
                <Route path="idle-stock" element={<IdleStockPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={CAN_VIEW_PRICE_INCREASES} />}>
                <Route path="prices" element={<PriceIncreasesPage />} />
              </Route>
              <Route element={<ProtectedRoute anyOf={CAN_VIEW_SCORES} />}>
                <Route path="suppliers" element={<ScoresPage />} />
                <Route path="suppliers/:supplierId" element={<ScorecardPage />} />
              </Route>
            </Route>
          </Route>
          <Route path="admin" element={<AdminLayout />}>
            <Route index element={<AdminStart />} />
            <Route element={<ProtectedRoute anyOf={['system.manage']} />}>
              <Route path="users" element={<UsersPage />} />
              <Route path="roles" element={<RolesPage />} />
              <Route path="approval-rules" element={<ApprovalRulesPage />} />
              <Route path="settings" element={<SettingsPage />} />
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
