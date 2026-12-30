import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDate, today } from '../../lib/format.js';

export const PLAN_STATUSES = {
  draft: { label: 'Draft', tone: 'unknown' },
  confirmed: { label: 'Confirmed', tone: 'waiting' },
  in_progress: { label: 'In progress', tone: 'waiting' },
  completed: { label: 'Completed', tone: 'good' },
  cancelled: { label: 'Cancelled', tone: 'unknown' },
};

export function PlanStatus({ plan }) {
  const { label, tone } = PLAN_STATUSES[plan.status];
  const short = plan.short_materials;
  const problems = [
    plan.is_late && 'late',
    short > 0 && `${short} ${short === 1 ? 'material' : 'materials'} short`,
  ];
  const text = [label, ...problems.filter(Boolean)].join(', ');
  return <StatusBadge tone={text === label ? tone : 'bad'}>{text}</StatusBadge>;
}

export function BomStatus({ bom }) {
  if (bom.status === 'draft') return <StatusBadge tone="unknown">Draft</StatusBadge>;
  if (bom.status === 'retired') return <StatusBadge tone="unknown">Retired</StatusBadge>;
  if (bom.effective_from > today()) {
    return <StatusBadge tone="waiting">Active from {formatDate(bom.effective_from)}</StatusBadge>;
  }
  if (bom.effective_to && bom.effective_to < today()) {
    return <StatusBadge tone="unknown">Replaced</StatusBadge>;
  }
  return <StatusBadge tone="good">Active</StatusBadge>;
}

/** The days on which a version applies, in words. */
export function describeDays({ effective_from: from, effective_to: to }) {
  return to ? `${formatDate(from)} to ${formatDate(to)}` : `From ${formatDate(from)}`;
}
