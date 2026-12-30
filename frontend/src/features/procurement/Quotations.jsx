import { useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import RowActions from '../../components/RowActions.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDays, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useChooseQuotation } from './hooks.js';
import { AddQuotationDialog, EditQuotationDialog, RemoveQuotationDialog } from './quotationDialogs.jsx';

/** What suppliers offered for each line, side by side. */
export default function Quotations({ requisition, path, seesValue }) {
  const { can } = useAuth();
  const canEdit = requisition.actions.includes('edit') && can('supplier.view_prices');
  const lines = canEdit ? requisition.items : requisition.items.filter((item) => item.quotations.length > 0);
  if (lines.length === 0) return null;

  return (
    <section>
      <h2 className="wide-heading text-2xl">Quotations</h2>
      {canEdit && (
        <p className="mt-2 max-w-prose text-ink-soft">
          Add what each supplier offers, then choose one. The line takes over its supplier and price.
        </p>
      )}
      <div className="mt-5 space-y-8">
        {lines.map((item) => (
          <LineQuotations
            key={item.req_item_id}
            item={item}
            path={path}
            // Once it is approved, "today" says nothing about being on time.
            neededBy={['draft', 'submitted'].includes(requisition.status) ? requisition.needed_by : null}
            seesValue={seesValue}
            canEdit={canEdit}
          />
        ))}
      </div>
    </section>
  );
}

function LineQuotations({ item, path, neededBy, seesValue, canEdit }) {
  const [dialog, setDialog] = useState(null);
  const choose = useChooseQuotation(path);
  const close = () => setDialog(null);

  const columns = [
    {
      header: 'Supplier',
      className: 'min-w-44',
      render: (quotation) => (
        <>
          <p>{quotation.supplier_name}</p>
          {quotation.reference && <p className="text-sm text-ink-soft">{quotation.reference}</p>}
          {quotation.is_chosen && (
            <div className="mt-1">
              <StatusBadge tone="good">Chosen</StatusBadge>
            </div>
          )}
        </>
      ),
    },
    seesValue && {
      header: `Price per ${oneUnit(item.unit)}`,
      isNumber: true,
      render: ({ unit_price: price, value }) => (
        <>
          <p>{formatMoney(price)}</p>
          <p className="text-sm text-ink-soft">{formatMoney(value)} in total</p>
        </>
      ),
    },
    {
      header: 'Delivery',
      render: ({ lead_time_days: days }) => (
        <>
          <p>{formatDays(days)}</p>
          {isTooLate(days, neededBy) && <Warning>Later than needed</Warning>}
        </>
      ),
    },
    {
      header: 'Minimum order',
      render: ({ min_order_quantity: minimum }) => (
        <>
          <p>{formatQuantity(minimum, item.unit)}</p>
          {Number(minimum) > Number(item.quantity) && <Warning>More than requested</Warning>}
        </>
      ),
    },
    {
      header: 'Valid until',
      render: ({ valid_until: date }) =>
        date && (
          <>
            <p className="whitespace-nowrap">{formatDate(date)}</p>
            {isOver(date) && <Warning>Expired</Warning>}
          </>
        ),
    },
    canEdit && {
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (quotation) => (
        <RowActions
          name={`${quotation.supplier_name} for ${item.material_code}`}
          actions={{
            ...(!quotation.is_chosen && { Choose: () => choose.mutate(quotation.quotation_id) }),
            Edit: () => setDialog({ Dialog: EditQuotationDialog, quotation }),
            Remove: () => setDialog({ Dialog: RemoveQuotationDialog, quotation }),
          }}
        />
      ),
    },
  ].filter(Boolean);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h3 className="text-lg font-semibold">
          {item.material_code}, {formatQuantity(item.quantity, item.unit)}
        </h3>
        {canEdit && (
          <Button
            look="text"
            onClick={() => setDialog({ Dialog: AddQuotationDialog })}
            aria-label={`Add quotation for ${item.material_code}`}
          >
            Add quotation
          </Button>
        )}
      </div>
      {item.quotations.length > 0 ? (
        <Table
          label={`Quotations for ${item.material_code}`}
          columns={columns}
          rows={item.quotations}
          rowKey={(quotation) => quotation.quotation_id}
        />
      ) : (
        <p className="text-ink-soft">No quotations yet.</p>
      )}
      <ErrorMessage>{choose.error?.message}</ErrorMessage>
      {dialog && <dialog.Dialog item={item} path={path} quotation={dialog.quotation} onClose={close} />}
    </div>
  );
}

function Warning({ children }) {
  return (
    <div className="text-sm">
      <StatusBadge tone="waiting">{children}</StatusBadge>
    </div>
  );
}

function isTooLate(days, neededBy) {
  if (!neededBy) return false;
  const arrival = new Date();
  arrival.setDate(arrival.getDate() + days);
  return arrival > endOf(neededBy);
}

const isOver = (date) => new Date() > endOf(date);
const endOf = (date) => new Date(`${date}T23:59:59`);
