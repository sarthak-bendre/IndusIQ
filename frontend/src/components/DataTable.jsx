import ErrorMessage from './ErrorMessage.jsx';
import Table from './Table.jsx';

/**
 * A list from the API, one page at a time. columns: see Table.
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
      <Table label={label} columns={columns} rows={items} rowKey={rowKey} emptyText={emptyText} />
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
