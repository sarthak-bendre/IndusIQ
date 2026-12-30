import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useFieldArray, useForm, useWatch } from 'react-hook-form';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import { formatDays, formatMoney, oneUnit } from '../../lib/format.js';
import { useAdd, useList, useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import MaterialPicker from '../masterdata/MaterialPicker.jsx';
import { requisitionSchema } from './schemas.js';

const PATH = '/procurement/requisitions';
const EMPTY_LINE = {
  material_id: null,
  quantity: '',
  preferred_supplier_id: '',
  estimated_unit_price: '',
};

export function NewRequisitionPage() {
  const add = useAdd(PATH);
  // A material's page can link here with its code. Shortages come here with everything filled in.
  const [params] = useSearchParams();
  const { state } = useLocation();

  return (
    <RequisitionForm
      title="New requisition"
      confirm="Save draft"
      defaultValues={{
        justification: state?.justification ?? '',
        needed_by: state?.needed_by ?? '',
        items: (state?.items ?? [{}]).map((item) => ({ ...EMPTY_LINE, ...item })),
      }}
      firstMaterial={params.get('material') ?? ''}
      save={add.mutateAsync}
      cancelTo={state?.cancelTo ?? PATH}
    />
  );
}

export function EditRequisitionPage() {
  const { requisitionId } = useParams();
  const { data, error } = useRecord(`${PATH}/${requisitionId}`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;
  return <EditForm loaded={data} />;
}

function EditForm({ loaded }) {
  // What the form started from. If the page reloads its data, the version must stay the one that the
  // person's changes are based on.
  const [requisition] = useState(loaded);
  const path = `${PATH}/${requisition.requisition_id}`;
  const replace = useReplace(path);

  return (
    <RequisitionForm
      title={`Edit ${requisition.number}`}
      confirm="Save changes"
      defaultValues={{
        justification: requisition.justification,
        needed_by: requisition.needed_by ?? '',
        items: requisition.items.map((item) => ({
          ...item,
          preferred_supplier_id: String(item.preferred_supplier_id ?? ''),
          estimated_unit_price: item.estimated_unit_price ?? '',
        })),
      }}
      save={(values) => replace.mutateAsync({ ...values, version: requisition.version })}
      cancelTo={path}
    />
  );
}

function RequisitionForm({ title, confirm, defaultValues, firstMaterial, save, cancelTo }) {
  const navigate = useNavigate();
  const form = useForm({ resolver: zodResolver(requisitionSchema), defaultValues });
  const { register, control, handleSubmit, setError, formState } = form;
  const { errors, isSubmitting } = formState;
  const lines = useFieldArray({ control, name: 'items' });

  async function submit(values) {
    try {
      const { data } = await save(values);
      navigate(`${PATH}/${data.requisition_id}`, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">{title}</h1>
      <div className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-[1fr_12rem]">
        <FormField
          label="Why is this needed?"
          rows={2}
          error={errors.justification}
          {...register('justification')}
        />
        <FormField label="Needed by" type="date" error={errors.needed_by} {...register('needed_by')} />
      </div>
      <h2 className="wide-heading mt-10 mb-4 text-2xl">Materials</h2>
      <ul className="divide-y divide-steel border-y border-steel">
        {lines.fields.map((line, index) => (
          <li key={line.id} className="py-5">
            <Line
              form={form}
              line={line}
              index={index}
              initialText={index === 0 ? firstMaterial : ''}
              onRemove={lines.fields.length > 1 ? () => lines.remove(index) : null}
            />
          </li>
        ))}
      </ul>
      <Button
        look="text"
        className="mt-4"
        onClick={() => lines.append({ ...EMPTY_LINE, isAdded: true }, { shouldFocus: false })}
      >
        Add another material
      </Button>
      <FormButtons
        error={errors.root}
        confirm={confirm}
        isBusy={isSubmitting}
        onCancel={() => navigate(cancelTo)}
      />
    </form>
  );
}

function Line({ form, line, index, initialText, onRemove }) {
  const { can } = useAuth();
  const { register, setValue, getFieldState, control, formState } = form;
  const path = (name) => `items.${index}.${name}`;
  const field = (name) => ({ error: getFieldState(path(name), formState).error, ...register(path(name)) });
  const [picked, setPicked] = useState(null);
  const materialId = useWatch({ control, name: path('material_id') });
  const material = picked ?? line;

  return (
    <div className="grid items-start gap-5 sm:grid-cols-2 lg:grid-cols-[1.4fr_7rem_1.6fr_9rem_auto]">
      {line.material_code ? (
        <div>
          <p className="mb-1.5 font-medium">Material</p>
          <p>{line.material_code}</p>
          <p className="text-sm text-ink-soft">{line.material_name}</p>
          <LineError error={field('material_id').error} />
        </div>
      ) : (
        <MaterialPicker
          initialText={initialText}
          autoFocus={line.isAdded}
          error={field('material_id').error}
          onPick={(found) => {
            setPicked(found);
            setValue(path('material_id'), found?.material_id ?? null, { shouldValidate: Boolean(found) });
            // They belong to the material that was here before.
            setValue(path('preferred_supplier_id'), '');
            setValue(path('estimated_unit_price'), '');
          }}
        />
      )}
      <FormField
        label="Quantity"
        inputMode="decimal"
        autoComplete="off"
        hint={material.unit}
        {...field('quantity')}
      />
      {can('supplier.view_prices') && (
        <>
          <SupplierField
            material={material}
            materialId={materialId}
            current={line}
            field={field('preferred_supplier_id')}
            onPrice={(price) => setValue(path('estimated_unit_price'), price, { shouldValidate: true })}
          />
          <FormField
            label={material.unit ? `Price per ${oneUnit(material.unit)}` : 'Price'}
            inputMode="decimal"
            autoComplete="off"
            hint="Leave empty for the standard cost"
            {...field('estimated_unit_price')}
          />
        </>
      )}
      {onRemove && (
        <Button
          look="text"
          className="justify-self-start lg:mt-9"
          onClick={onRemove}
          aria-label={`Remove ${material.material_code ?? `line ${index + 1}`}`}
        >
          Remove
        </Button>
      )}
    </div>
  );
}

function LineError({ error }) {
  return error ? <p className="mt-1.5 text-sm font-medium text-error">{error.message}</p> : null;
}

/** Suppliers who sell this material. Choosing one also fills in their price. */
function SupplierField({ material, materialId, current, field, onPrice }) {
  const { data } = useList(
    `/materials/${materialId}/suppliers`,
    { page_size: 100 },
    { enabled: Boolean(materialId) },
  );
  const offers = materialId
    ? (data?.items ?? []).filter((offer) => offer.is_active && offer.supplier_is_active)
    : [];
  const options = offers.map((offer) => ({
    value: String(offer.supplier_id),
    label: `${offer.supplier_name}, ${formatMoney(offer.unit_price)}, ${formatDays(offer.lead_time_days)}`,
  }));
  // A supplier can be chosen from a quotation without being on this material's list.
  const chosen = current.preferred_supplier_id;
  if (chosen && !options.some(({ value }) => value === chosen)) {
    options.unshift({ value: chosen, label: current.preferred_supplier_name });
  }

  return (
    <FormField
      label="Supplier, if you know one"
      options={[{ value: '', label: 'Not chosen' }, ...options]}
      disabled={!material.material_id}
      {...field}
      onChange={(event) => {
        field.onChange(event);
        const offer = offers.find(({ supplier_id: id }) => String(id) === event.target.value);
        onPrice(offer?.unit_price ?? '');
      }}
    />
  );
}
