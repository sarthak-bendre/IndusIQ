import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDateTime } from '../../lib/format.js';

const DECISIONS = {
  waiting: { tone: 'unknown', label: 'After the step before it' },
  pending: { tone: 'waiting', label: 'Waiting for a decision' },
  approved: { tone: 'good', label: 'Approved' },
  rejected: { tone: 'bad', label: 'Rejected' },
  not_needed: { tone: 'unknown', label: 'Not asked' },
};

/** Who has to agree, who did, and what was said before. */
export default function Approvals({ requisition }) {
  const { status, version, approvals, steps_if_submitted: nextSteps } = requisition;
  const isDraft = status === 'draft';
  const steps = isDraft ? [] : approvals.filter((step) => step.document_version === version);
  const earlier = approvals.filter((step) => !steps.includes(step) && step.decided_at);

  return (
    <section>
      <h2 className="wide-heading mb-3 text-2xl">Approval</h2>
      {isDraft && (
        <p>
          {nextSteps.length > 0
            ? `After it is submitted, it needs the ${nextSteps.join(' and then the ')}.`
            : 'It can be submitted once every material has a price.'}
        </p>
      )}
      {steps.length > 0 && (
        <ol className="divide-y divide-steel border-y border-steel">
          {steps.map((step) => (
            <Step key={step.step_number} step={step} />
          ))}
        </ol>
      )}
      {earlier.length > 0 && (
        <>
          <h3 className="mt-6 mb-2 font-semibold">Earlier decisions</h3>
          <ul className="divide-y divide-steel border-y border-steel">
            {earlier.map((step) => (
              <Step key={`${step.document_version} ${step.step_number}`} step={step} />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function Step({ step }) {
  const { tone, label } = DECISIONS[step.decision];
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
        <span className="font-medium">{step.role_name}</span>
        <StatusBadge tone={tone}>{label}</StatusBadge>
      </div>
      {step.decided_at && (
        <p className="mt-1 text-ink-soft">
          {step.approver_name}, {formatDateTime(step.decided_at)}
        </p>
      )}
      {step.comment && <p className="mt-1 break-words">{step.comment}</p>}
    </li>
  );
}
