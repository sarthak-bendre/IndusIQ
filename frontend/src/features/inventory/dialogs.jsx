import { useState } from 'react';

import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useStockAction } from '../../lib/records.js';
import MaterialPicker from '../masterdata/MaterialPicker.jsx';
import { countSchema, issueSchema, receiveSchema, transferSchema } from './schemas.js';
import { useWarehouseOptions } from './useWarehouseOptions.js';

const REASONS = {
  receipts: ['Opening stock', 'Returned from production', 'Free sample'],
  issues: ['Used in production', 'Scrapped', 'Sent for testing'],
  transfers: ['Refill the production line', 'Make room'],
  adjustments: ['Regular count', 'Damaged', 'Lost'],
};

/** crypto.randomUUID would be shorter, but browsers offer it only over HTTPS. */
function newRequestKey() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), (part) => part.toString(16)).join('-');
}

/** One stock action. `fixed` holds the values that are sent but not asked for. */
function StockDialog({ title, confirm, action, schema, defaultValues, fixed, onClose, children }) {
  // One key for as long as the dialog is open, so sending it twice counts once.
  const [requestKey] = useState(newRequestKey);
  const change = useStockAction(action, requestKey);

  return (
    <FormDialog
      title={title}
      confirm={confirm}
      schema={schema}
      defaultValues={{ ...defaultValues, reason: '', reference: '' }}
      save={(values) => change.mutateAsync({ ...fixed, ...values })}
      onClose={onClose}
    >
      {(field, setValue) => (
        <>
          {children(field, setValue)}
          <FormField
            label="Reason"
            autoComplete="off"
            hint={`Such as ${REASONS[action][0]}`}
            suggestions={REASONS[action].map((value) => ({ value }))}
            {...field('reason')}
          />
          <FormField
            label="Document number, if there is one"
            autoComplete="off"
            {...field('reference')}
          />
        </>
      )}
    </FormDialog>
  );
}

export function ReceiveDialog({ onClose }) {
  const [material, setMaterial] = useState(null);
  const warehouses = useWarehouseOptions('Choose a warehouse', { is_active: true });

  return (
    <StockDialog
      title="Receive stock"
      confirm="Receive stock"
      action="receipts"
      schema={receiveSchema}
      defaultValues={{ material_id: null, warehouse_id: '', quantity: '' }}
      onClose={onClose}
    >
      {(field, setValue) => (
        <>
          <MaterialPicker
            error={field('material_id').error}
            onPick={(picked) => {
              setMaterial(picked);
              setValue('material_id', picked?.material_id ?? null, { shouldValidate: Boolean(picked) });
            }}
          />
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Warehouse" options={warehouses} {...field('warehouse_id')} />
            <FormField
              label="Quantity"
              inputMode="decimal"
              autoComplete="off"
              hint={material?.unit}
              {...field('quantity')}
            />
          </div>
        </>
      )}
    </StockDialog>
  );
}

export function IssueDialog({ balance, onClose }) {
  return (
    <StockDialog
      title={`Issue ${balance.material_code}`}
      confirm="Issue stock"
      action="issues"
      schema={issueSchema}
      defaultValues={{ quantity: '' }}
      fixed={{ material_id: balance.material_id, warehouse_id: balance.warehouse_id }}
      onClose={onClose}
    >
      {(field) => (
        <>
          <Available balance={balance} />
          <FormField
            label="Quantity"
            inputMode="decimal"
            autoComplete="off"
            hint={balance.unit}
            {...field('quantity')}
          />
        </>
      )}
    </StockDialog>
  );
}

export function TransferDialog({ balance, onClose }) {
  const others = useWarehouseOptions('Choose a warehouse', { is_active: true }).filter(
    ({ value }) => value !== String(balance.warehouse_id),
  );

  return (
    <StockDialog
      title={`Transfer ${balance.material_code}`}
      confirm="Transfer stock"
      action="transfers"
      schema={transferSchema}
      defaultValues={{ to_warehouse_id: '', quantity: '' }}
      fixed={{ material_id: balance.material_id, from_warehouse_id: balance.warehouse_id }}
      onClose={onClose}
    >
      {(field) => (
        <>
          <Available balance={balance} />
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="To warehouse" options={others} {...field('to_warehouse_id')} />
            <FormField
              label="Quantity"
              inputMode="decimal"
              autoComplete="off"
              hint={balance.unit}
              {...field('quantity')}
            />
          </div>
        </>
      )}
    </StockDialog>
  );
}

export function CountDialog({ balance, onClose }) {
  return (
    <StockDialog
      title={`Count ${balance.material_code}`}
      confirm="Save count"
      action="adjustments"
      schema={countSchema}
      defaultValues={{ counted_quantity: '' }}
      fixed={{
        material_id: balance.material_id,
        warehouse_id: balance.warehouse_id,
        expected_quantity: balance.quantity_on_hand,
      }}
      onClose={onClose}
    >
      {(field) => (
        <>
          <p>
            IndusIQ shows {formatQuantity(balance.quantity_on_hand, balance.unit)} in{' '}
            {balance.warehouse_code}. Enter what is really there, and the difference is recorded.
          </p>
          <FormField
            label="Counted quantity"
            inputMode="decimal"
            autoComplete="off"
            hint={balance.unit}
            {...field('counted_quantity')}
          />
        </>
      )}
    </StockDialog>
  );
}

function Available({ balance }) {
  return (
    <p>
      {formatQuantity(balance.quantity_available, balance.unit)} available in {balance.warehouse_code}.
    </p>
  );
}
