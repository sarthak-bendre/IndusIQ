import StatusBadge from '../../components/StatusBadge.jsx';

export const ORDER_STATUSES = {
  draft: { label: 'Draft', tone: 'unknown' },
  sent: { label: 'Sent', tone: 'waiting' },
  partially_received: { label: 'Partly received', tone: 'waiting' },
  received: { label: 'Received', tone: 'good' },
  closed: { label: 'Closed', tone: 'good' },
  cancelled: { label: 'Cancelled', tone: 'unknown' },
};
export const DELIVERY_STATUSES = {
  pending_inspection: { label: 'Waiting for inspection', tone: 'waiting' },
  completed: { label: 'Inspected', tone: 'good' },
};

export function OrderStatus({ order }) {
  const { label, tone } = ORDER_STATUSES[order.status];
  if (order.is_late) return <StatusBadge tone="bad">{label}, late</StatusBadge>;
  return <StatusBadge tone={tone}>{label}</StatusBadge>;
}

export function DeliveryStatus({ delivery }) {
  const { label, tone } = DELIVERY_STATUSES[delivery.status];
  return <StatusBadge tone={tone}>{label}</StatusBadge>;
}

/** Choices for a status filter. */
export const statusOptions = (statuses) => [
  { value: '', label: 'All' },
  ...Object.entries(statuses).map(([value, { label }]) => ({ value, label })),
];
