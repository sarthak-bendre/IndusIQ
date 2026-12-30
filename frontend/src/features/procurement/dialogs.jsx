import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { formatMoney } from '../../lib/format.js';
import { useAdd } from '../../lib/records.js';
import { approveSchema, rejectSchema } from './schemas.js';

export function SubmitDialog({ requisition, path, onClose }) {
  const submit = useAdd(`${path}/submit`);
  return (
    <ConfirmDialog
      title={`Submit ${requisition.number}?`}
      confirm="Submit"
      change={submit}
      value={{ version: requisition.version }}
      onClose={onClose}
    >
      <p>It cannot be changed while it waits for approval. If it is rejected, you can revise it.</p>
    </ConfirmDialog>
  );
}

export function ApproveDialog({ requisition, path, onClose }) {
  const approve = useAdd(`${path}/approve`);
  const later = requisition.approvals
    .filter(({ document_version: version, decision }) => version === requisition.version && decision === 'waiting')
    .map((step) => step.role_name);

  return (
    <FormDialog
      title={`Approve ${requisition.number}`}
      confirm="Approve"
      schema={approveSchema}
      defaultValues={{ comment: '' }}
      save={({ comment }) => approve.mutateAsync({ version: requisition.version, comment })}
      onClose={onClose}
    >
      {(field) => (
        <>
          <p>
            Its value is {formatMoney(requisition.total_value)}.{' '}
            {later.length > 0
              ? `After you, it goes to the ${later.join(' and then the ')}.`
              : 'Yours is the last approval it needs.'}
          </p>
          <FormField label="Comment, if you have one" rows={2} {...field('comment')} />
        </>
      )}
    </FormDialog>
  );
}

/** For an approved requisition. A rejected one has nothing to lose, so nobody is asked. */
export function ReviseDialog({ requisition, path, onClose }) {
  const revise = useAdd(`${path}/revise`);
  return (
    <ConfirmDialog
      title={`Revise ${requisition.number}?`}
      confirm="Revise"
      change={revise}
      onClose={onClose}
    >
      <p>
        It goes back to being a draft and has to be approved again. Until then, nothing more in it can be
        ordered. Orders that were already sent go on.
      </p>
    </ConfirmDialog>
  );
}

export function RejectDialog({ requisition, path, onClose }) {
  const reject = useAdd(`${path}/reject`);
  return (
    <FormDialog
      title={`Reject ${requisition.number}`}
      confirm="Reject"
      schema={rejectSchema}
      defaultValues={{ comment: '' }}
      save={({ comment }) => reject.mutateAsync({ version: requisition.version, comment })}
      onClose={onClose}
    >
      {(field) => (
        <FormField
          label="Reason"
          rows={3}
          hint={`${requisition.requested_by_name} sees this, and can then revise the requisition.`}
          {...field('comment')}
        />
      )}
    </FormDialog>
  );
}
