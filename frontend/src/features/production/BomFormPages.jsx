import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useFieldArray, useForm } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import { today } from '../../lib/format.js';
import { useAdd, useList, useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import MaterialPicker from '../masterdata/MaterialPicker.jsx';
import { bomSchema } from './schemas.js';

const EMPTY_LINE = { material_id: null, quantity_per_unit: '', scrap_percent: '' };

export function NewBomPage() {
  const { productId } = useParams();
  const { data: product, error } = useRecord(`/products/${productId}`);
  const versions = useList('/production/boms', { product_id: productId, page_size: 1 });
  const previousId = versions.data?.items[0]?.bom_id;
  // A new version is mostly the last one with a small change, so start from that.
  const previous = useList(`/production/boms/${previousId}`, undefined, { enabled: Boolean(previousId) });
  const problem = error ?? versions.error ?? previous.error;

  if (problem) return <ErrorMessage>{problem.message}</ErrorMessage>;
  if (!product || !versions.data || (previousId && !previous.data)) return <p role="status">Loading</p>;
  return <NewForm product={product} previous={previous.data} />;
}

function NewForm({ product, previous }) {
  const add = useAdd('/production/boms');
  return (
    <BomForm
      title={previous ? 'New BOM version' : 'New BOM'}
      product={product}
      intro={previous && `This starts as a copy of version ${previous.version}.`}
      confirm="Save draft"
      defaultValues={{
        effective_from: today(),
        note: '',
        items: previous ? toLines(previous) : [EMPTY_LINE],
      }}
      save={(values) => add.mutateAsync({ ...values, product_id: product.product_id })}
      cancelTo={`/production/products/${product.product_id}`}
    />
  );
}

export function EditBomPage() {
  const { bomId } = useParams();
  const { data, error } = useRecord(`/production/boms/${bomId}`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;
  return <EditForm loaded={data} />;
}

function EditForm({ loaded }) {
  // What the form started from. If the page reloads its data, the revision must stay the one that the
  // person's changes are based on.
  const [bom] = useState(loaded);
  const replace = useReplace(`/production/boms/${bom.bom_id}`);

  return (
    <BomForm
      title={`Edit BOM version ${bom.version}`}
      product={bom}
      confirm="Save changes"
      defaultValues={{ effective_from: bom.effective_from, note: bom.note ?? '', items: toLines(bom) }}
      save={(values) => replace.mutateAsync({ ...values, revision: bom.revision })}
      cancelTo={`/production/products/${bom.product_id}/boms/${bom.bom_id}`}
    />
  );
}

const toLines = ({ items }) =>
  items.map((item) => ({ ...item, scrap_percent: Number(item.scrap_percent) ? item.scrap_percent : '' }));

function BomForm({ title, product, intro, confirm, defaultValues, save, cancelTo }) {
  const navigate = useNavigate();
  const form = useForm({ resolver: zodResolver(bomSchema), defaultValues });
  const { register, control, handleSubmit, setError, formState } = form;
  const { errors, isSubmitting } = formState;
  const lines = useFieldArray({ control, name: 'items' });

  async function submit(values) {
    try {
      const { data } = await save(values);
      navigate(`/production/products/${data.product_id}/boms/${data.bom_id}`, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">{title}</h1>
      <p className="mt-2 max-w-prose text-lg">
        {product.product_code} {product.product_name}
      </p>
      {intro && <p className="mt-3 max-w-prose text-ink-soft">{intro}</p>}
      <div className="mt-6 grid max-w-3xl items-start gap-5 sm:grid-cols-[14rem_1fr]">
        <FormField
          label="Applies from"
          type="date"
          hint="Plans that start then or later use it"
          error={errors.effective_from}
          {...register('effective_from')}
        />
        <FormField
          label="What is different, if anything"
          autoComplete="off"
          error={errors.note}
          {...register('note')}
        />
      </div>
      <h2 className="wide-heading mt-10 mb-2 text-2xl">Materials for one piece</h2>
      <ul className="max-w-4xl divide-y divide-steel border-y border-steel">
        {lines.fields.map((line, index) => (
          <li key={line.id} className="py-5">
            <Line
              form={form}
              line={line}
              index={index}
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

function Line({ form, line, index, onRemove }) {
  const { register, setValue, getFieldState, formState } = form;
  const path = (name) => `items.${index}.${name}`;
  const field = (name) => ({ error: getFieldState(path(name), formState).error, ...register(path(name)) });
  const [picked, setPicked] = useState(null);
  const material = picked ?? line;
  const name = material.material_code ?? `line ${index + 1}`;
  const { error } = field('material_id');

  return (
    <div className="grid items-start gap-5 sm:grid-cols-[1fr_9rem_9rem_auto]">
      {line.material_code ? (
        <div>
          <p className="mb-1.5 font-medium">Material</p>
          <p>{line.material_code}</p>
          <p className="text-sm text-ink-soft">{line.material_name}</p>
          {error && <p className="mt-1.5 text-sm font-medium text-error">{error.message}</p>}
        </div>
      ) : (
        <MaterialPicker
          autoFocus={line.isAdded}
          error={error}
          onPick={(found) => {
            setPicked(found);
            setValue(path('material_id'), found?.material_id ?? null, { shouldValidate: Boolean(found) });
          }}
        />
      )}
      <FormField
        label="Quantity"
        aria-label={`Quantity of ${name}`}
        inputMode="decimal"
        autoComplete="off"
        hint={material.unit}
        {...field('quantity_per_unit')}
      />
      <FormField
        label="Scrap, %"
        aria-label={`Scrap of ${name}, %`}
        inputMode="decimal"
        autoComplete="off"
        hint="Extra for waste"
        {...field('scrap_percent')}
      />
      {onRemove && (
        <Button
          look="text"
          className="justify-self-start sm:mt-9"
          onClick={onRemove}
          aria-label={`Remove ${name}`}
        >
          Remove
        </Button>
      )}
    </div>
  );
}
