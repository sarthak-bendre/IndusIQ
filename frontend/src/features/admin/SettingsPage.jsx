import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { z } from 'zod';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import { optional, quantity } from '../../lib/formRules.js';
import { useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';

const PATH = '/settings';
const schema = z.object({
  company_name: optional(120),
  company_address: optional(300),
  over_receipt_percent: quantity.refine((text) => Number(text) <= 50, 'Enter 50 or less'),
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
