import {
  daysSince,
  formatDate,
  formatDays,
  formatMoney,
  formatQuantity,
} from '../../lib/format.js';

/**
 * permissions: who gets this kind, as in services/alerts.py.
 * describe: what to show, from the details that the API sends for this kind.
 */
export const KINDS = {
  shortage: {
    label: 'Shortage',
    tone: 'bad',
    permissions: ['production.manage', 'purchase_order.manage'],
    describe: (alert) => ({
      title: `${alert.material_code} is ${formatQuantity(alert.shortage, alert.unit)} short`,
      note:
        `${alert.material_name}. From ${formatDate(alert.short_from)}, ` +
        `needed by ${alert.plans.map(({ number }) => number).join(', ')}`,
      to: '/production/shortages',
    }),
  },
  late_order: {
    label: 'Late order',
    tone: 'bad',
    permissions: ['purchase_order.manage', 'requisition.approve'],
    describe: (alert) => ({
      title: `${alert.number} is ${formatDays(daysSince(alert.expected_date))} late`,
      note: `From ${alert.supplier_name}, expected on ${formatDate(alert.expected_date)}`,
      to: `/procurement/orders/${alert.po_id}`,
    }),
  },
  approval: {
    label: 'Approval',
    tone: 'waiting',
    permissions: ['requisition.approve', 'requisition.approve_high_value'],
    describe: (alert) => ({
      title: `${alert.number} waits for your decision`,
      note: `${alert.justification}. ${formatMoney(alert.total_value)}, raised by ${alert.requested_by_name}`,
      to: `/procurement/requisitions/${alert.requisition_id}`,
    }),
  },
  price_increase: {
    label: 'Price increase',
    tone: 'waiting',
    permissions: ['requisition.approve', 'requisition.approve_high_value'],
    describe: (alert) => ({
      title: `${alert.material_code} costs ${Number(alert.increase_percent)}% more`,
      note:
        `${formatMoney(alert.unit_price)} instead of ${formatMoney(alert.last_price)}, ` +
        `on ${alert.number} from ${alert.supplier_name}`,
      to: `/procurement/orders/${alert.po_id}`,
    }),
  },
  reorder: {
    label: 'Reorder',
    tone: 'waiting',
    permissions: ['requisition.create'],
    describe: (alert) => ({
      title: `Time to order ${formatQuantity(alert.suggested, alert.unit)} of ${alert.material_code}`,
      note:
        `${alert.material_name}. The projected stock is ${formatQuantity(alert.projected, alert.unit)}, ` +
        `and the reorder point ${formatQuantity(alert.reorder_point, alert.unit)}`,
      to: `/materials/${alert.material_id}`,
    }),
  },
};
