import { zodResolver } from '@hookform/resolvers/zod';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate, useParams } from 'react-router';

import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormButtons from '../../components/FormButtons.jsx';
import FormField from '../../components/FormField.jsx';
import MessagePage from '../../components/MessagePage.jsx';
import { formatQuantity } from '../../lib/format.js';
import { useRecord, useStockAction } from '../../lib/records.js';
import { sendFilledLines, showApiError } from '../../lib/showApiError.js';
import { issueSchema } from './schemas.js';

/** The storekeeper hands reserved materials over to production. */
export default function IssuePage() {
  const { planId } = useParams();
  const path = `/production/plans/${planId}`;
  const { data: plan, error } = useRecord(path);
  const issue = useStockAction(`${path}/issues`);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!plan) return <p role="status">Loading</p>;
  // Issuing everything can make this untrue, just before the plan's page opens.
  if (!plan.actions.includes('issue') && issue.isIdle) {
    return (
      <MessagePage title={`Nothing is waiting to be issued for ${plan.number}`}>
        <Link to={path} className="text-link">
          Look at {plan.number}
        </Link>
      </MessagePage>
    );
  }
  return <IssueForm loaded={plan} path={path} save={issue.mutateAsync} />;
}

function IssueForm({ loaded, path, save }) {
  const navigate = useNavigate();
  // Reloading the plan must not move the lines under the person's hands.
  const [plan] = useState(loaded);
  const lines = plan.materials.flatMap((material) =>
    material.reservations.map((held) => ({ ...material, ...held })),
  );
  const defaultValues = {
    items: lines.map(({ material_id, warehouse_id, quantity }) => ({ material_id, warehouse_id, quantity })),
  };
  const { register, handleSubmit, setError, formState } = useForm({
    resolver: zodResolver(issueSchema),
    defaultValues,
  });
  const { errors, isSubmitting } = formState;

  async function submit(values) {
    try {
      await sendFilledLines(save, values);
      navigate(path, { replace: true });
    } catch (error) {
      showApiError(error, setError, Object.keys(defaultValues));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate>
      <h1 className="wide-heading text-3xl md:text-4xl">Issue materials for {plan.number}</h1>
      <p className="mt-2 max-w-prose text-lg">
        {formatQuantity(plan.planned_quantity, 'pcs')} of {plan.product_name}
      </p>
      <p className="mt-3 max-w-prose text-ink-soft">
        These are reserved for the plan. What you issue leaves the stock. Clear a quantity to issue that
        material later.
      </p>
      <ul className="mt-6 max-w-3xl divide-y divide-steel border-y border-steel">
        {lines.map((line, index) => (
          <li
            key={`${line.material_id} ${line.warehouse_id}`}
            className="grid items-start gap-5 py-5 sm:grid-cols-[1fr_15rem]"
          >
            <div>
              <p className="font-medium">{line.material_code}</p>
              <p className="text-ink-soft">{line.material_name}</p>
              <p className="mt-1">From {line.warehouse_code}</p>
            </div>
            <FormField
              label="Quantity"
              aria-label={`Quantity of ${line.material_code} from ${line.warehouse_code}`}
              inputMode="decimal"
              autoComplete="off"
              hint={`${formatQuantity(line.quantity, line.unit)} reserved`}
              error={errors.items?.[index]?.quantity}
              {...register(`items.${index}.quantity`)}
            />
          </li>
        ))}
      </ul>
      <FormButtons
        error={errors.root}
        confirm="Issue materials"
        isBusy={isSubmitting}
        onCancel={() => navigate(path)}
      />
    </form>
  );
}
