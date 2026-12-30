/** columns: [{ header, render(row), className, isNumber }] */
export default function Table({ label, columns, rows, rowKey, emptyText }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="overflow-x-auto bg-white">
      <table className="w-full text-left">
        <thead className="border-b-2 border-ink">
          <tr>
            {columns.map(({ header, isNumber }) => (
              <th
                key={header}
                scope="col"
                className={`px-4 py-3 font-semibold whitespace-nowrap ${isNumber ? 'text-right' : ''}`}
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-steel">
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map(({ header, render, className = '', isNumber }) => (
                <td
                  key={header}
                  className={`px-4 py-3 align-top ${isNumber ? 'text-right whitespace-nowrap' : ''} ${className}`}
                >
                  {render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="px-4 py-8 text-ink-soft">{emptyText}</p>}
    </div>
  );
}
