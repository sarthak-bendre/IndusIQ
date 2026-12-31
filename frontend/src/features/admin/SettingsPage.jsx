import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import { optional, quantity } from '../../lib/formRules.js';
import { useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import { PARTS } from '../analytics/scoreParts.js';

const PATH = '/settings';
const atMost = (most) => quantity.refine((text) => Number(text) <= most, `Enter ${most} or less`);
const WEIGHTS = PARTS.map(({ name, label }) => ({ name: `score_weight_${name}`, label }));
const sumOfWeights = (values) => WEIGHTS.reduce((sum, { name }) => sum + Number(values[name] || 0), 0);
const schema = z
  .object({
    company_name: optional(120),
    company_address: optional(300),
    over_receipt_percent: atMost(50),
    ...Object.fromEntries(WEIGHTS.map(({ name }) => [name, atMost(100)])),
  })
  .refine((values) => sumOfWeights(values).toFixed(2) === '100.00', {
    path: [WEIGHTS.at(-1).name],
    error: ({ input }) => `Together the four must be 100. They are now ${sumOfWeights(input)}.`,
  });

export default function SettingsPage() {
  const { data, error } = useRecord(PATH);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!data) return <p role="status">Loading</p>;

  return (
    <div className="max-w-xl">
      <h1 className="wide-heading mb-6 text-3xl md:text-4xl">Settings</h1>
      {/* The key starts a fresh form after each save. */}
      <SettingsForm key={JSON.stringify(data)} settings={data} />
    </div>
  );
}

function SettingsForm({ settings }) {
  const save = useReplace(PATH);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      company_name: settings.company_name ?? '',
      company_address: settings.company_address ?? '',
      over_receipt_percent: settings.over_receipt_percent,
      ...Object.fromEntries(WEIGHTS.map(({ name }) => [name, settings[name]])),
    },
  });

  async function submit(values) {
    try {
      await save.mutateAsync(values);
    } catch (error) {
      showApiError(error, setError, Object.keys(values));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-5">
      <FormField
        label="Company name"
        autoComplete="off"
        hint="Printed on purchase orders"
        error={errors.company_name}
        {...register('company_name')}
      />
      <FormField
        label="Company address"
        rows={3}
        error={errors.company_address}
        {...register('company_address')}
      />
      <FormField
        label="Extra goods that may be received, in percent"
        inputMode="decimal"
        autoComplete="off"
        hint="With 5, an order for 100 pieces accepts up to 105. With 0, never more than ordered."
        error={errors.over_receipt_percent}
        {...register('over_receipt_percent')}
      />
      <fieldset className="border-t border-steel pt-5">
        <legend className="wide-heading pr-3 text-2xl">Supplier score</legend>
        <p className="mb-4 text-ink-soft">
          How much each part counts, in percent. A change also applies to earlier periods.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          {WEIGHTS.map(({ name, label }) => (
            <FormField
              key={name}
              label={label}
              inputMode="decimal"
              autoComplete="off"
              error={errors[name]}
              {...register(name)}
            />
          ))}
        </div>
      </fieldset>
      <ErrorMessage>{errors.root?.message}</ErrorMessage>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={!isDirty || isSubmitting}>
          Save changes
        </Button>
        {isDirty && (
          <Button look="secondary" onClick={() => reset()}>
            Undo changes
          </Button>
        )}
      </div>
    </form>
  );
}
