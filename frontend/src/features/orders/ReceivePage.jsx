import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate, useParams } from 'react-router';

import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import MessagePage from '../../components/MessagePage.jsx';
import { formatQuantity, today } from '../../lib/format.js';
import { useRecord, useStockAction } from '../../lib/records.js';
import { sendFilledLines, showApiError } from '../../lib/showApiError.js';
import { useWarehouseOptions } from '../inventory/useWarehouseOptions.js';
import { deliverySchema } from './schemas.js';

export default function ReceivePage() {
  const { orderId } = useParams();
  const { data: order, error } = useRecord(`/procurement/purchase-orders/${orderId}`);
  const receive = useStockAction(`/procurement/purchase-orders/${orderId}/receipts`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!order) return <p role="status">Loading</p>;
  // Saving the delivery can make this untrue, just before the delivery's page opens.
  if (!order.actions.includes('receive') && receive.isIdle) {
    return (
      <MessagePage title={`Nothing more can be received for ${order.number}`}>
        <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
          Look at {order.number}
        </Link>
      </MessagePage>
    );
  }
  return <DeliveryForm loaded={order} save={receive.mutateAsync} />;
}

function DeliveryForm({ loaded, save }) {
  const navigate = useNavigate();
  // Reloading the order must not move the lines under the person's hands.
  const [order] = useState(loaded);
  const lines = order.items.filter((item) => Number(item.receivable_quantity) > 0);
  const warehouses = useWarehouseOptions('Choose a warehouse', { is_active: true });
  const defaultValues = {
    warehouse_id: String(order.warehouse_id),
    received_on: today(),
    delivery_note: '',
    items: lines.map((item) => ({ po_item_id: item.po_item_id, quantity: '' })),
  };
  const { register, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(deliverySchema),
    defaultValues,
  });
  const { errors, isSubmitting } = formState;

  async function submit(values) {
    try {
      const { data } = await sendFilledLines(save, values);
      navigate(`/procurement/deliveries/${data.receipt_id}`, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">Delivery for {order.number}</h1>
      <p className="mt-2 max-w-prose text-lg">From {order.supplier_name}</p>
      <p className="mt-3 max-w-prose text-ink-soft">
        Write down what arrived, good or not. It is added to stock after the inspection.
      </p>
      <div className="mt-6 grid max-w-3xl items-start gap-5 sm:grid-cols-3">
        <FormField
          label="Warehouse"
          options={warehouses}
          error={errors.warehouse_id}
          {...register('warehouse_id')}
        />
        <FormField
          label="Arrived on"
          type="date"
          max={today()}
          error={errors.received_on}
          {...register('received_on')}
        />
        <FormField
          label="Delivery note number"
          autoComplete="off"
          hint="If the supplier gave one"
          error={errors.delivery_note}
          {...register('delivery_note')}
        />
      </div>
      <h2 className="wide-heading mt-10 mb-2 text-2xl">Materials</h2>
      <p className="mb-4 max-w-prose text-ink-soft">Leave a quantity empty if that material did not arrive.</p>
      <ul className="max-w-3xl divide-y divide-steel border-y border-steel">
        {lines.map((line, index) => (
          <li key={line.po_item_id} className="grid items-start gap-5 py-5 sm:grid-cols-[1fr_15rem]">
            <div>
              <p className="font-medium">{line.material_code}</p>
              <p className="text-ink-soft">{line.material_name}</p>
            </div>
            <FormField
              label="Quantity"
              aria-label={`Quantity of ${line.material_code}`}
              inputMode="decimal"
              autoComplete="off"
              hint={describeLimit(line)}
              error={errors.items?.[index]?.quantity}
              {...register(`items.${index}.quantity`)}
            />
          </li>
        ))}
      </ul>
      <FormButtons
        error={errors.root}
        confirm="Record delivery"
        isBusy={isSubmitting}
        onCancel={() => navigate(`/procurement/orders/${order.po_id}`)}
      />
    </form>
  );
}

function describeLimit({ due_quantity: due, receivable_quantity: most, unit }) {
  const text = `${formatQuantity(due, unit)} still due`;
  return most === due ? text : `${text}, at most ${formatQuantity(most, unit)}`;
}
