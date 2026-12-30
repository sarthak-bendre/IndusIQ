import ErrorMessage from './ErrorMessage.jsx';

/**
 * columns: [{ header, render(row), className, isNumber }]
 * query: a TanStack query whose data is { items, total, page, page_size }
 */
export default function DataTable({ label, columns, query, rowKey, emptyText, onPageChange }) {
  const { data, error, isPlaceholderData } = query;
  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;

  const { items, total, page, page_size: pageSize } = data;
  const lastPage = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className={isPlaceholderData ? 'opacity-60' : ''}>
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
            {items.map((row) => (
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
        {items.length === 0 && <p className="px-4 py-8 text-ink-soft">{emptyText}</p>}
      </div>
      {total > 0 && (
        <nav aria-label="Pages" className="mt-4 flex flex-wrap items-center justify-between gap-4">
          <p className="text-ink-soft">
            {`${(page - 1) * pageSize + 1} to ${(page - 1) * pageSize + items.length} of ${total}`}
          </p>
          {lastPage > 1 && (
            <div className="flex gap-5">
              <PageButton disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
                Previous
              </PageButton>
              <PageButton disabled={page >= lastPage} onClick={() => onPageChange(page + 1)}>
                Next
              </PageButton>
            </div>
          )}
        </nav>
      )}
    </div>
  );
}

function PageButton(props) {
  return (
    <button
      type="button"
      className="text-link cursor-pointer disabled:cursor-default disabled:text-ink-soft disabled:no-underline"
      {...props}
    />
  );
}
