import { useId } from 'react';
import { Link } from 'react-router';

import { formatRupees } from '../../lib/format.js';

const MOST = 8;

/** Amounts from large to small, with a bar for each. rows: [{ name, amount, to }] */
export default function BarList({ title, rows, emptyText }) {
  const id = useId();
  const total = (list) => list.reduce((sum, { amount }) => sum + Number(amount), 0);
  // One more row costs less space than a row that says "1 other".
  const shown = rows.length > MOST + 1 ? rows.slice(0, MOST) : rows;
  const others = rows.slice(shown.length);
  const lines = others.length
    ? [...shown, { name: `${others.length} others`, amount: total(others) }]
    : shown;
  const largest = Math.max(...lines.map(({ amount }) => Number(amount)), 1);

  return (
    <section aria-labelledby={id}>
      <h2 id={id} className="wide-heading mb-3 text-2xl">
        {title}
      </h2>
      <div className="bg-white px-4 py-3">
        {rows.length === 0 && <p className="py-3 text-ink-soft">{emptyText}</p>}
        <ul className="space-y-3">
          {lines.map(({ name, amount, to }) => (
            <li key={name}>
              <div className="flex justify-between gap-4">
                {to ? (
                  <Link to={to} className="text-link">
                    {name}
                  </Link>
                ) : (
                  <span>{name}</span>
                )}
                <span className="font-medium">{formatRupees(amount)}</span>
              </div>
              <div
                aria-hidden="true"
                className="mt-1 h-2 rounded-r-sm bg-chart"
                style={{ width: `${Math.max(0.5, (Number(amount) / largest) * 100)}%` }}
              />
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
