import { zodResolver } from '@hookform/resolvers/zod';
import { useFieldArray, useForm } from 'react-hook-form';
import { z } from 'zod';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import { positiveMoney } from '../../lib/formRules.js';
import { useRecord, useReplace } from '../../lib/records.js';
import { showApiError } from '../../lib/showApiError.js';
import { useRoles } from './hooks.js';

const PATH = '/approval-rules';
const role = z.string().min(1, 'Choose a role').transform(Number);
const schema = z.object({
  steps: z.array(
    z.discriminatedUnion('isFirst', [
      z.object({ isFirst: z.literal(true), role_id: role, above_value: z.string() }),
      z.object({ isFirst: z.literal(false), role_id: role, above_value: positiveMoney }),
    ]),
  ),
});

export default function ApprovalRulesPage() {
  const rules = useRecord(PATH);
  const roles = useRoles();
  const error = rules.error ?? roles.error;

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!rules.data || !roles.data) return <p role="status">Loading</p>;

  return (
    <div className="max-w-2xl">
      <h1 className="wide-heading text-3xl md:text-4xl">Approval rules</h1>
      <p className="mt-3 mb-6 max-w-prose text-ink-soft">
        Who approves a requisition depends on its value. A change applies to requisitions submitted from
        now on. Nobody approves their own.
      </p>
      {/* The key starts a fresh form after each save. */}
      <RulesForm key={JSON.stringify(rules.data)} rules={rules.data} roles={roles.data} />
    </div>
  );
}

const canApprove = (permission) => (candidate) => candidate.permissions.includes(permission);

function RulesForm({ rules, roles }) {
  const save = useReplace(PATH);
  const {
    register,
    control,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: {
      steps: rules.map((rule, index) => ({
        isFirst: index === 0,
        role_id: String(rule.role_id),
        above_value: rule.above_value,
      })),
    },
  });
  const steps = useFieldArray({ control, name: 'steps' });
  const firstRoles = roles.filter(canApprove('requisition.approve'));
  const laterRoles = roles.filter(canApprove('requisition.approve_high_value'));

  async function submit({ steps: values }) {
    try {
      await save.mutateAsync({
        steps: values.map(({ role_id: id, above_value: value }) => ({ role_id: id, above_value: value })),
      });
    } catch (error) {
      showApiError(error, setError, ['steps']);
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <ol className="divide-y divide-steel border-y border-steel">
        {steps.fields.map((step, index) => (
          <li key={step.id} className="grid items-start gap-5 py-5 sm:grid-cols-[1fr_1fr_5rem]">
            <FormField
              label={index === 0 ? 'First approval' : 'Then'}
              options={[
                { value: '', label: 'Choose a role' },
                ...(index === 0 ? firstRoles : laterRoles).map(({ role_id: id, role_name: name }) => ({
                  value: String(id),
                  label: name,
                })),
              ]}
              error={errors.steps?.[index]?.role_id}
              {...register(`steps.${index}.role_id`)}
            />
            {index === 0 ? (
              <p className="sm:mt-10">For every requisition</p>
            ) : (
              <FormField
                label="Only above, in rupees"
                inputMode="decimal"
                autoComplete="off"
                error={errors.steps?.[index]?.above_value}
                {...register(`steps.${index}.above_value`)}
              />
            )}
            {index > 0 && (
              <Button
                look="text"
                className="justify-self-start sm:mt-9"
                onClick={() => steps.remove(index)}
                aria-label={`Remove approval ${index + 1}`}
              >
                Remove
              </Button>
            )}
          </li>
        ))}
      </ol>
      {steps.fields.length <= laterRoles.length && (
        <Button
          look="text"
          className="mt-4"
          onClick={() => steps.append({ isFirst: false, role_id: '', above_value: '' })}
        >
          Add another approval
        </Button>
      )}
      <p className="mt-4 text-sm text-ink-soft">
        A role is listed here if it may approve requisitions. You can change that under Roles.
      </p>
      <div className="mt-6 space-y-5">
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
      </div>
    </form>
  );
}
