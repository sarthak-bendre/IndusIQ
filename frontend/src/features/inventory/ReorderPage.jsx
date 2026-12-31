import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import DownloadButton from '../../components/DownloadButton.jsx';
import { formatDays, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useList } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { useRequest } from '../procurement/useRequest.js';
import { describeRequest, explainPoint, isSuggested } from './reorderRules.js';

const PATH = '/analytics/reorder';
const Small = ({ children }) => (
  <p className="text-sm whitespace-normal text-ink-soft">{children}</p>
);

const COLUMNS = [
  { header: 'Material', className: 'min-w-44', render: (item) => <MaterialName item={item} /> },
  {
    header: 'Projected stock',
    isNumber: true,
    render: (item) => (
      <>
        <p>{formatQuantity(item.projected_quantity, item.unit)}</p>
        <Small>{formatQuantity(item.on_hand_quantity, item.unit)} in stock</Small>
        {Number(item.incoming_quantity) > 0 && (
          <Small>{formatQuantity(item.incoming_quantity, item.unit)} to come</Small>
        )}
        {Number(item.needed_quantity) > 0 && (
          <Small>{formatQuantity(item.needed_quantity, item.unit)} needed by plans</Small>
        )}
      </>
    ),
  },
  {
    header: 'Lasts',
    className: 'whitespace-nowrap',
    render: ({ days_left: days }) => (days === null ? 'Not in use' : formatDays(days)),
  },
  {
    header: 'Reorder point',
    className: 'min-w-44',
    render: (item) => (
      <>
        <p>{formatQuantity(item.reorder_point, item.unit)}</p>
        <Small>{explainPoint(item)}</Small>
      </>
    ),
  },
];

const suggestion = (request) => ({
  header: 'Suggested order',
  className: 'min-w-40',
  render: (item) => {
    const quantity = formatQuantity(item.suggested_quantity, item.unit);
    return (
      <>
        <p>{isSuggested(item) ? quantity : 'Nothing more'}</p>
        {Number(item.requested_quantity) > 0 && (
          <Small>{formatQuantity(item.requested_quantity, item.unit)} already requested</Small>
        )}
        {request && isSuggested(item) && (
          <Button
            look="text"
            aria-label={`Request ${quantity} of ${item.material_code}`}
            onClick={() => request(describeRequest([item]))}
          >
            Request
          </Button>
        )}
      </>
    );
  },
});

const SUPPLIER = {
  header: 'Supplier',
  className: 'min-w-52',
  render: (item) =>
    item.supplier_name ? (
      <>
        <p>{item.supplier_name}</p>
        <Small>
          At least {formatQuantity(item.min_order_quantity, item.unit)}
          {Number(item.pack_size) !== 1 && `, in packs of ${formatQuantity(item.pack_size, item.unit)}`}
        </Small>
        {item.unit_price !== null && (
          <Small>
            {formatMoney(item.unit_price)} per {oneUnit(item.unit)}
          </Small>
        )}
      </>
    ) : (
      'Nobody sells it yet'
    ),
};

export default function ReorderPage() {
  const [filters, setFilters] = useUrlFilters();
  // As many as one requisition can hold, so that all of them can be requested together.
  const materials = useList(PATH, { ...filters, page_size: 100 });
  const request = useRequest();
  const suggested = materials.data?.items.filter(isSuggested) ?? [];

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="wide-heading text-3xl md:text-4xl">To reorder</h1>
        <div className="flex flex-wrap gap-3">
          <DownloadButton path={`${PATH}/export`} />
          {request && suggested.length > 1 && (
            <Button onClick={() => request(describeRequest(suggested))}>
              Request all {suggested.length}
            </Button>
          )}
        </div>
      </div>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        These materials are down to their reorder point: what is left lasts about as long as a delivery
        takes. Projected stock is what is in stock, plus what suppliers still owe, minus what confirmed
        plans still need. The first to run out comes first.
      </p>
      <DataTable
        label="To reorder"
        columns={[...COLUMNS, suggestion(request), SUPPLIER]}
        query={materials}
        rowKey={(item) => item.material_id}
        emptyText="Nothing to reorder. Every material is above its reorder point."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </>
  );
}
