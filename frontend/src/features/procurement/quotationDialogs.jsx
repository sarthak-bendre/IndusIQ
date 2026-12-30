import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { oneUnit } from '../../lib/format.js';
import { useAdd, useList, useRemove, useReplace } from '../../lib/records.js';
import { toFormValues } from '../masterdata/schemas.js';
import { newQuotationSchema, quotationSchema } from './schemas.js';

const FIELDS = ['unit_price', 'lead_time_days', 'min_order_quantity', 'reference', 'valid_until'];

export function AddQuotationDialog({ item, path, onClose }) {
  const add = useAdd(`${path}/items/${item.req_item_id}/quotations`);
  const suppliers = useList('/suppliers', { is_active: true, page_size: 100 });
  const offers = useList(`/materials/${item.material_id}/suppliers`, { page_size: 100 });
  const used = item.quotations.map((quotation) => quotation.supplier_id);
  const free = (suppliers.data?.items ?? []).filter(({ supplier_id: id }) => !used.includes(id));

  return (
    <FormDialog
      title={`Quotation for ${item.material_code}`}
      confirm="Add quotation"
      schema={newQuotationSchema}
      defaultValues={{ ...toFormValues({ min_order_quantity: 1 }, FIELDS), supplier_id: '' }}
      save={add.mutateAsync}
      onClose={onClose}
    >
      {(field, setValue) => {
        const supplier = field('supplier_id');
        return (
          <>
            <FormField
              label="Supplier"
              options={[
                { value: '', label: 'Choose a supplier' },
                ...free.map(({ supplier_id: id, name }) => ({ value: String(id), label: name })),
              ]}
              {...supplier}
              onChange={(event) => {
                supplier.onChange(event);
                // Their usual terms are a good start.
                const offer = offers.data?.items.find(
                  ({ supplier_id: id }) => String(id) === event.target.value,
                );
                for (const name of FIELDS.slice(0, 3)) {
                  if (offer) setValue(name, String(offer[name]), { shouldValidate: true });
                }
              }}
            />
            <QuotationFields item={item} field={field} />
          </>
        );
      }}
    </FormDialog>
  );
}

export function EditQuotationDialog({ item, path, quotation, onClose }) {
  const replace = useReplace(`${path}/quotations/${quotation.quotation_id}`);
  return (
    <FormDialog
      title={`Quotation from ${quotation.supplier_name}`}
      confirm="Save changes"
      schema={quotationSchema}
      defaultValues={toFormValues(quotation, FIELDS)}
      save={replace.mutateAsync}
      onClose={onClose}
    >
      {(field) => <QuotationFields item={item} field={field} />}
    </FormDialog>
  );
}

export function RemoveQuotationDialog({ path, quotation, onClose }) {
  const remove = useRemove(`${path}/quotations/${quotation.quotation_id}`);
  return (
    <ConfirmDialog
      title={`Remove the quotation from ${quotation.supplier_name}?`}
      confirm="Remove"
      change={remove}
      onClose={onClose}
    >
      <p>You can add it again later. The audit log keeps what it said.</p>
    </ConfirmDialog>
  );
}

function QuotationFields({ item, field }) {
  return (
    <>
      <div className="grid gap-5 sm:grid-cols-2">
        <FormField
          label={`Price per ${oneUnit(item.unit)}`}
          inputMode="decimal"
          autoComplete="off"
          {...field('unit_price')}
        />
        <FormField label="Delivery in days" inputMode="numeric" autoComplete="off" {...field('lead_time_days')} />
        <FormField
          label={`Minimum order in ${item.unit}`}
          inputMode="decimal"
          autoComplete="off"
          {...field('min_order_quantity')}
        />
        <FormField label="Valid until" type="date" {...field('valid_until')} />
      </div>
      <FormField label="Quotation number, if there is one" autoComplete="off" {...field('reference')} />
    </>
  );
}
