import { zodResolver } from '@hookform/resolvers/zod';
import { useForm, useWatch } from 'react-hook-form';
import { Link, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatQuantity } from '../../lib/format.js';
import { useRecord, useStockAction } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import MaterialName from '../masterdata/MaterialName.jsx';
import { DeliveryStatus } from './OrderStatus.jsx';
import { inspectionSchema } from './schemas.js';

export default function DeliveryPage() {
  const { deliveryId } = useParams();
  const { can } = useAuth();
  const path = `/procurement/receipts/${deliveryId}`;
  const { data: delivery, error } = useRecord(path);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!delivery) return <p role="status">Loading</p>;

  const isWaiting = delivery.status === 'pending_inspection';
  const inspector = isWaiting
    ? null
    : `${delivery.inspected_by_name}, ${formatDateTime(delivery.inspected_at)}`;

  return (
    <div className="space-y-10">
      <div>
        <h1 className="wide-heading text-3xl md:text-4xl">{delivery.number}</h1>
        <p className="mt-1 text-lg">From {delivery.supplier_name}</p>
        <div className="mt-3">
          <DeliveryStatus delivery={delivery} />
        </div>
      </div>
      <div className="grid items-start gap-x-10 lg:grid-cols-2">
        <DetailList
          details={[
            [
              'Order',
              <Link key="order" to={`/procurement/orders/${delivery.po_id}`} className="text-link">
                {delivery.po_number}
              </Link>,
            ],
            ['Arrived on', formatDate(delivery.received_on)],
            ['Warehouse', `${delivery.warehouse_code}, ${delivery.warehouse_name}`],
          ]}
        />
        <DetailList
          details={[
            ['Delivery note', delivery.delivery_note],
            ['Recorded by', `${delivery.received_by_name}, ${formatDateTime(delivery.created_at)}`],
            ['Inspected by', inspector],
          ]}
        />
      </div>
      {isWaiting && can('stock.move') ? (
        <InspectionForm key={delivery.receipt_id} delivery={delivery} path={path} />
      ) : (
        <section>
          <h2 className="wide-heading mb-4 text-2xl">Materials</h2>
          <Table
            label="Materials"
            columns={isWaiting ? ARRIVED : [...ARRIVED, ...RESULT]}
            rows={delivery.items}
            rowKey={(item) => item.receipt_item_id}
          />
        </section>
      )}
    </div>
  );
}

const ARRIVED = [
  { header: 'Material', render: (item) => <MaterialName item={item} /> },
  { header: 'Arrived', isNumber: true, render: (item) => formatQuantity(item.quantity, item.unit) },
];
const RESULT = [
  {
    header: 'Added to stock',
    isNumber: true,
    render: (item) => formatQuantity(item.accepted_quantity, item.unit),
  },
  { header: 'Rejected', isNumber: true, render: (item) => formatQuantity(item.rejected_quantity, item.unit) },
  { header: 'What was wrong', render: (item) => item.reason },
];

function InspectionForm({ delivery, path }) {
  const inspect = useStockAction(`${path}/inspect`);
  const { register, control, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(inspectionSchema),
    defaultValues: {
      items: delivery.items.map((item) => ({
        receipt_item_id: item.receipt_item_id,
        arrived: item.quantity,
        accepted_quantity: '',
        reason: '',
      })),
    },
  });
  const { errors, isSubmitting } = formState;

  async function submit({ items }) {
    try {
      await inspect.mutateAsync({ items: items.map(({ arrived: _, ...result }) => result) });
    } catch (error) {
      showApiError(error, setError, ['items']);
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="max-w-3xl">
      <h2 className="wide-heading mb-2 text-2xl">Inspection</h2>
      <p className="mb-4 max-w-prose text-ink-soft">
        Count what is good. It is added to stock in {delivery.warehouse_code}. The rest is rejected and stays
        due on {delivery.po_number}. An inspection cannot be changed afterwards.
      </p>
      <ul className="divide-y divide-steel border-y border-steel">
        {delivery.items.map((item, index) => (
          <InspectedLine
            key={item.receipt_item_id}
            item={item}
            index={index}
            control={control}
            register={register}
            errors={errors.items?.[index]}
          />
        ))}
      </ul>
      <div className="mt-8 space-y-5">
        <ErrorMessage>{errors.root?.message}</ErrorMessage>
        <Button type="submit" disabled={isSubmitting}>
          Finish inspection
        </Button>
      </div>
    </form>
  );
}

function InspectedLine({ item, index, control, register, errors }) {
  const accepted = useWatch({ control, name: `items.${index}.accepted_quantity` });
  const rejected = Number(item.quantity) - Number(accepted.replaceAll(',', ''));
  const isRejecting = accepted.trim() !== '' && rejected > 0;

  return (
    <li className="grid items-start gap-5 py-5 sm:grid-cols-[1fr_11rem_1.2fr]">
      <div>
        <p className="font-medium">{item.material_code}</p>
        <p className="text-ink-soft">{item.material_name}</p>
      </div>
      <FormField
        label="Accepted"
        aria-label={`Accepted of ${item.material_code}`}
        inputMode="decimal"
        autoComplete="off"
        hint={`${formatQuantity(item.quantity, item.unit)} arrived`}
        error={errors?.accepted_quantity}
        {...register(`items.${index}.accepted_quantity`)}
      />
      {isRejecting && (
        <FormField
          label={`What is wrong with the other ${formatQuantity(rejected, item.unit)}?`}
          autoComplete="off"
          error={errors?.reason}
          {...register(`items.${index}.reason`)}
        />
      )}
    </li>
  );
}
