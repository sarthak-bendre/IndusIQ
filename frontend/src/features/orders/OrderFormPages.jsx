import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';

import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import MessagePage from '../../components/MessagePage.jsx';
import { formatDate, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useAdd, useList, useRecord, useReplace } from '../../lib/records.js';
import { sendFilledLines, showApiError } from '../../lib/showApiError.js';
import { useWarehouseOptions } from '../inventory/useWarehouseOptions.js';
import { isApproved } from '../procurement/RequisitionStatus.jsx';
import { orderSchema } from './schemas.js';

const PATH = '/procurement/purchase-orders';

/** Opened from a requisition: /procurement/orders/new?requisition=5 */
export function NewOrderPage() {
  const [params] = useSearchParams();
  const { data: requisition, error } = useRecord(`/procurement/requisitions/${params.get('requisition')}`);
  const add = useAdd(PATH);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!requisition) return <p role="status">Loading</p>;
  // Saving the order makes this untrue, just before the order's page opens.
  if (!requisition.actions.includes('order') && add.isIdle) {
    return (
      <MessagePage title={`Nothing in ${requisition.number} can be ordered`}>
        It is not approved, or everything in it is on an order already.{' '}
        <Link to={`/procurement/requisitions/${requisition.requisition_id}`} className="text-link">
          Look at {requisition.number}
        </Link>
      </MessagePage>
    );
  }
  return (
    <OrderForm
      title="New order"
      confirm="Save draft"
      loadedRequisition={requisition}
      save={(values) => add.mutateAsync({ ...values, requisition_id: requisition.requisition_id })}
      cancelTo={`/procurement/requisitions/${requisition.requisition_id}`}
    />
  );
}

export function EditOrderPage() {
  const { orderId } = useParams();
  const { data: order, error } = useRecord(`${PATH}/${orderId}`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!order) return <p role="status">Loading</p>;
  return <EditForm loaded={order} />;
}

function EditForm({ loaded }) {
  // What the form started from. If the page reloads its data, the version must stay the one that the
  // person's changes are based on.
  const [order] = useState(loaded);
  const { data: requisition, error } = useRecord(`/procurement/requisitions/${order.requisition_id}`);
  const replace = useReplace(`${PATH}/${order.po_id}`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!requisition) return <p role="status">Loading</p>;
  if (!isApproved(requisition)) {
    return (
      <MessagePage title={`${order.number} has to wait`}>
        {requisition.number} is being revised. This order can be edited once it is approved again.{' '}
        <Link to={`/procurement/orders/${order.po_id}`} className="text-link">
          Look at {order.number}
        </Link>
      </MessagePage>
    );
  }
  return (
    <OrderForm
      title={`Edit ${order.number}`}
      confirm="Save changes"
      loadedRequisition={requisition}
      order={order}
      save={(values) => replace.mutateAsync({ ...values, version: order.version })}
      cancelTo={`/procurement/orders/${order.po_id}`}
    />
  );
}

/** The approved lines with what this order may still take of each. */
function orderableLines(requisition, order) {
  return requisition.items
    .map((item) => {
      const current = order?.items.find((each) => each.req_item_id === item.req_item_id);
      // What is on this order counts as ordered, but this order may keep it.
      const most = Number(item.remaining_quantity) + Number(current?.quantity ?? 0);
      return { ...item, current, most: String(Number(most.toFixed(3))) };
    })
    .filter((item) => Number(item.most) > 0);
}

function OrderForm({ title, confirm, loadedRequisition, order, save, cancelTo }) {
  const navigate = useNavigate();
  // Reloading the requisition must not move the lines under the person's hands.
  const [requisition] = useState(loadedRequisition);
  const [lines] = useState(() => orderableLines(requisition, order));
  const suppliers = useSupplierOptions(lines, order);
  const warehouses = useWarehouseOptions('Choose a warehouse', { is_active: true });
  const defaultValues = {
    supplier_id: String(order?.supplier_id ?? lines[0]?.preferred_supplier_id ?? ''),
    warehouse_id: String(order?.warehouse_id ?? ''),
    expected_date: order?.expected_date ?? '',
    note: order?.note ?? '',
    items: lines.map(({ req_item_id: id, current, most, estimated_unit_price: price }) => ({
      req_item_id: id,
      quantity: order ? (current?.quantity ?? '') : most,
      unit_price: current?.unit_price ?? price,
    })),
  };
  const { register, control, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(orderSchema),
    defaultValues,
  });
  const { errors, isSubmitting } = formState;
  const supplierId = useWatch({ control, name: 'supplier_id' });
  // A line that was approved for one supplier can only go to that one.
  const isFor = ({ preferred_supplier_id: id }) => id === null || String(id) === supplierId;
  const others = supplierId ? lines.filter((line) => !isFor(line)).length : 0;

  async function submit(values) {
    try {
      const { data } = await sendFilledLines(save, values, (_line, index) => isFor(lines[index]));
      navigate(`/procurement/orders/${data.po_id}`, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">{title}</h1>
      <p className="mt-2 max-w-prose text-lg">
        For {requisition.number}, {requisition.justification}
      </p>
      <div className="mt-6 grid max-w-3xl items-start gap-5 sm:grid-cols-2">
        <FormField
          label="Supplier"
          options={[{ value: '', label: 'Choose a supplier' }, ...suppliers]}
          error={errors.supplier_id}
          {...register('supplier_id')}
        />
        <FormField
          label="Deliver to"
          options={warehouses}
          error={errors.warehouse_id}
          {...register('warehouse_id')}
        />
        <FormField
          label="Expected on"
          type="date"
          hint={requisition.needed_by && `Needed by ${formatDate(requisition.needed_by)}`}
          error={errors.expected_date}
          {...register('expected_date')}
        />
        <FormField
          label="Note for the supplier, if you have one"
          rows={2}
          error={errors.note}
          {...register('note')}
        />
      </div>
      <h2 className="wide-heading mt-10 mb-2 text-2xl">Materials</h2>
      <p className="mb-4 max-w-prose text-ink-soft">
        Order at most what was approved. Leave a quantity empty to order that material later.
      </p>
      <ul className="max-w-3xl divide-y divide-steel border-y border-steel">
        {lines.map((line, index) =>
          isFor(line) ? (
            <li key={line.req_item_id} className="grid items-start gap-5 py-5 sm:grid-cols-[1fr_11rem_11rem]">
              <div>
                <p className="font-medium">{line.material_code}</p>
                <p className="text-ink-soft">{line.material_name}</p>
              </div>
              <FormField
                label="Quantity"
                aria-label={`Quantity of ${line.material_code}`}
                inputMode="decimal"
                autoComplete="off"
                hint={`At most ${formatQuantity(line.most, line.unit)}`}
                error={errors.items?.[index]?.quantity}
                {...register(`items.${index}.quantity`)}
              />
              <FormField
                label={`Price per ${oneUnit(line.unit)}`}
                aria-label={`Price per ${oneUnit(line.unit)} of ${line.material_code}`}
                inputMode="decimal"
                autoComplete="off"
                hint={`At most ${formatMoney(line.estimated_unit_price)}`}
                error={errors.items?.[index]?.unit_price}
                {...register(`items.${index}.unit_price`)}
              />
            </li>
          ) : null,
        )}
      </ul>
      {others > 0 && (
        <p className="mt-4 max-w-prose text-ink-soft">
          {others === 1 ? '1 other material was' : `${others} other materials were`} approved from another
          supplier. Write a separate order for that.
        </p>
      )}
      <FormButtons
        error={errors.root}
        confirm={confirm}
        isBusy={isSubmitting}
        onCancel={() => navigate(cancelTo)}
      />
    </form>
  );
}

/** The suppliers that were approved. Any active one, if a line was approved without a supplier. */
function useSupplierOptions(lines, order) {
  const isOpen = lines.some((line) => line.preferred_supplier_id === null);
  const { data } = useList('/suppliers', { is_active: true, page_size: 100 }, { enabled: isOpen });
  const names = new Map();
  if (order) names.set(order.supplier_id, order.supplier_name);
  for (const { preferred_supplier_id: id, preferred_supplier_name: name } of lines) {
    if (id !== null) names.set(id, name);
  }
  for (const { supplier_id: id, name } of data?.items ?? []) names.set(id, name);
  return [...names].map(([id, name]) => ({ value: String(id), label: name }));
}
