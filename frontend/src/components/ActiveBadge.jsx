import StatusBadge from './StatusBadge.jsx';

export default function ActiveBadge({ isActive }) {
  return isActive ? (
    <StatusBadge tone="good">Active</StatusBadge>
  ) : (
    <StatusBadge tone="unknown">Deactivated</StatusBadge>
  );
}
