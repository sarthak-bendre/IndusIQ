import StatusBadge from '../../components/StatusBadge.jsx';

export const STATUSES = {
  draft: { label: 'Draft', tone: 'unknown' },
  submitted: { label: 'Waiting for approval', tone: 'waiting' },
  approved: { label: 'Approved', tone: 'good' },
  rejected: { label: 'Rejected', tone: 'bad' },
  partly_ordered: { label: 'Partly ordered', tone: 'good' },
  ordered: { label: 'Ordered', tone: 'good' },
};

export const isApproved = ({ status }) => ['approved', 'partly_ordered', 'ordered'].includes(status);

export default function RequisitionStatus({ requisition }) {
  const { label, tone } = STATUSES[requisition.status];
  return (
    <StatusBadge tone={tone}>
      {requisition.waiting_for ? `Waiting for the ${requisition.waiting_for}` : label}
    </StatusBadge>
  );
}
