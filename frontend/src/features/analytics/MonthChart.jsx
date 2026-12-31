import { lazy, Suspense, useId } from 'react';

import Table from '../../components/Table.jsx';
import { formatMoney } from '../../lib/format.js';

const MonthColumns = lazy(() => import('./MonthColumns.jsx'));

/** One amount for each month. rows: [{ name: 'Dec 2026', amount: '1449.40' }] */
export default function MonthChart({ title, rows, children }) {
  const id = useId();
  return (
    <figure aria-labelledby={id}>
      <figcaption id={id} className="wide-heading mb-3 text-2xl">
        {title}
      </figcaption>
      <div className="bg-white p-4">
        <div className="h-64">
          <Suspense fallback={<p role="status">Loading</p>}>
            <MonthColumns rows={rows.map((row) => ({ ...row, amount: Number(row.amount) }))} />
          </Suspense>
        </div>
        <details className="mt-3">
          <summary className="cursor-pointer text-link">Show the numbers</summary>
          <div className="mt-3">
            <Table
              label={title}
              rows={rows}
              rowKey={(row) => row.name}
              columns={[
                { header: 'Month', render: (row) => row.name },
                { header: 'Amount', isNumber: true, render: (row) => formatMoney(row.amount) },
              ]}
            />
          </div>
        </details>
      </div>
      {children}
    </figure>
  );
}
