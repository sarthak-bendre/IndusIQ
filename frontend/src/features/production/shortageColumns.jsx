import StatusBadge from '../../components/StatusBadge.jsx';
import { formatQuantity } from '../../lib/format.js';
import MaterialName from '../masterdata/MaterialName.jsx';

export const MATERIAL = {
  header: 'Material',
  className: 'min-w-44',
  render: (item) => <MaterialName item={item} />,
};

/** A quantity, and perhaps small lines below it that explain it. */
export const amount = (header, name, explain) => ({
  header,
  isNumber: true,
  render: (item) => (
    <>
      <p>{formatQuantity(item[name], item.unit)}</p>
      {explain?.(item)}
    </>
  ),
});

export const Small = ({ children }) => (
  <p className="text-sm whitespace-normal text-ink-soft">{children}</p>
);

/** What is short, for one plan or for all of them. explain: more to show below the last quantity. */
export const shortColumns = (explain) => [
  {
    header: 'Shortage',
    isNumber: true,
    render: (item) => <Short item={item} name="shortage" tone="bad" />,
  },
  {
    header: 'With safety stock',
    isNumber: true,
    render: (item) => (
      <>
        <Short item={item} name="shortage_with_safety_stock" tone="waiting" />
        {Number(item.requested_quantity) > 0 && (
          <Small>{formatQuantity(item.requested_quantity, item.unit)} requested</Small>
        )}
        {explain?.(item)}
      </>
    ),
  },
];

function Short({ item, name, tone }) {
  if (!Number(item[name])) return <p className="text-ink-soft">None</p>;
  return (
    <div>
      <StatusBadge tone={tone}>
        <span className="font-semibold">{formatQuantity(item[name], item.unit)}</span>
      </StatusBadge>
    </div>
  );
}

/** Whether a requisition should ask for more of this material. */
export const isWanted = (item) => Number(item.to_request_quantity) > 0;
