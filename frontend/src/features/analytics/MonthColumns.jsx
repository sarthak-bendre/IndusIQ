import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { formatRupees, formatShortRupees } from '../../lib/format.js';

const TEXT = { fill: 'var(--color-ink-soft)', fontSize: 14 };

/** Only MonthChart uses this file, so that the chart library is loaded with the first chart. */
export default function MonthColumns({ rows }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--color-steel)" />
        <XAxis dataKey="name" tick={TEXT} tickLine={false} axisLine={{ stroke: 'var(--color-ink-soft)' }} />
        <YAxis tick={TEXT} tickLine={false} axisLine={false} width={72} tickFormatter={formatShortRupees} />
        <Tooltip content={<Reading />} cursor={{ fill: 'var(--color-floor)' }} isAnimationActive={false} />
        <Bar
          dataKey="amount"
          fill="var(--color-chart)"
          maxBarSize={24}
          radius={[4, 4, 0, 0]}
          activeBar={{ fill: 'var(--color-layout)' }}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

function Reading({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="border border-steel bg-white px-3 py-2">
      <p className="font-semibold">{formatRupees(payload[0].value)}</p>
      <p className="text-sm text-ink-soft">{label}</p>
    </div>
  );
}
