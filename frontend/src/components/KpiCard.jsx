import { Link } from 'react-router';

import StatusBadge from './StatusBadge.jsx';

/** Figures side by side, on one board, at most three in a row. Its children are KpiCards. */
export function KpiBoard({ label, isTwoWide, children }) {
  return (
    <ul aria-label={label} className={`grid gap-px sm:grid-cols-2 ${isTwoWide ? '' : 'xl:grid-cols-3'}`}>
      {children}
    </ul>
  );
}

/**
 * One figure. With to, the whole card opens the records behind it.
 * tone: the colour of a lamp, see StatusBadge. note: what the figure means, in a few words.
 */
export default function KpiCard({ label, value, note, tone, to }) {
  const content = (
    <>
      <span className={`block font-medium ${to ? 'group-hover:underline' : ''}`}>
        {tone ? <StatusBadge tone={tone}>{label}</StatusBadge> : label}
      </span>
      <span className="wide-heading mt-3 block text-4xl proportional-nums">{value}</span>
      <span className="mt-2 block text-sm text-ink-soft">{note}</span>
    </>
  );
  return (
    <li className="bg-white ring-1 ring-steel">
      {to ? (
        <Link to={to} className="group block h-full px-5 py-5 hover:bg-floor">
          {content}
        </Link>
      ) : (
        <div className="px-5 py-5">{content}</div>
      )}
    </li>
  );
}
