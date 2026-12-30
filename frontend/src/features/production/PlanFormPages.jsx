import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { useNavigate, useParams, useSearchParams } from 'react-router';

import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import { today } from '../../lib/format.js';
import { useAdd, useList, useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import { planSchema } from './schemas.js';

const PATH = '/production/plans';

export function NewPlanPage() {
  const add = useAdd(PATH);
  // A product's page can link here with its ID.
  const [params] = useSearchParams();

  return (
    <PlanForm
      title="New production plan"
      confirm="Save draft"
      defaultValues={{
        product_id: params.get('product') ?? '',
        planned_quantity: '',
        start_date: '',
        due_date: '',
        note: '',
      }}
      save={add.mutateAsync}
      cancelTo={PATH}
    />
  );
}

export function EditPlanPage() {
  const { planId } = useParams();
  const { data, error } = useRecord(`${PATH}/${planId}`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;
  return <EditForm loaded={data} />;
}

function EditForm({ loaded }) {
  // What the form started from. If the page reloads its data, the version must stay the one that the
  // person's changes are based on.
  const [plan] = useState(loaded);
  const path = `${PATH}/${plan.plan_id}`;
  const replace = useReplace(path);

  return (
    <PlanForm
      title={`Edit ${plan.number}`}
      confirm="Save changes"
      defaultValues={{
        product_id: String(plan.product_id),
        planned_quantity: String(plan.planned_quantity),
        start_date: plan.start_date,
        due_date: plan.due_date,
        note: plan.note ?? '',
      }}
      save={(values) => replace.mutateAsync({ ...values, version: plan.version })}
      cancelTo={path}
    />
  );
}

function PlanForm({ title, confirm, defaultValues, save, cancelTo }) {
  const navigate = useNavigate();
  const { data } = useList('/products', { is_active: true, page_size: 100 });
  const products = data?.items ?? [];
  const { register, control, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(planSchema),
    defaultValues,
  });
  const { errors, isSubmitting } = formState;
  const [productId, start] = useWatch({ control, name: ['product_id', 'start_date'] });
  const product = products.find(({ product_id: id }) => String(id) === productId);
  const field = (name) => ({ error: errors[name], ...register(name) });

  async function submit(values) {
    try {
      const { data: plan } = await save(values);
      navigate(`${PATH}/${plan.plan_id}`, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">{title}</h1>
      <div className="mt-6 grid max-w-3xl items-start gap-5 sm:grid-cols-2">
        <FormField
          label="Product"
          options={[
            { value: '', label: 'Choose a product' },
            ...products.map(({ product_id: id, product_code: code, product_name: name }) => ({
              value: String(id),
              label: `${code}, ${name}`,
            })),
          ]}
          hint={product && describeBom(product)}
          {...field('product_id')}
        />
        <FormField
          label="How many"
          inputMode="numeric"
          autoComplete="off"
          hint="Whole pieces"
          {...field('planned_quantity')}
        />
        <FormField
          label="Production starts"
          type="date"
          min={today()}
          hint="Materials must be there before this day"
          {...field('start_date')}
        />
        <FormField label="Finished by" type="date" min={start || today()} {...field('due_date')} />
        <div className="sm:col-span-2">
          <FormField label="Note, if there is one" rows={2} {...field('note')} />
        </div>
      </div>
      <FormButtons
        error={errors.root}
        confirm={confirm}
        isBusy={isSubmitting}
        onCancel={() => navigate(cancelTo)}
      />
    </form>
  );
}

function describeBom({ current_bom_version: version }) {
  return version ? `BOM version ${version} applies today` : 'It has no active BOM yet';
}
