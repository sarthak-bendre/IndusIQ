import { z } from 'zod';

import { optional, required } from '../lib/formRules.js';
import FormDialog from './FormDialog.jsx';
import FormField from './FormField.jsx';

const REQUIRED = z.object({ reason: required(500, 'Say why, so that others understand it later') });
const OPTIONAL = z.object({ reason: optional(500) });

/** Asks why before ending something for good. change: the mutation, run with { reason }. */
export default function ReasonDialog({ title, confirm, change, isOptional, onClose, children }) {
  return (
    <FormDialog
      title={title}
      confirm={confirm}
      dismiss="Go back"
      schema={isOptional ? OPTIONAL : REQUIRED}
      defaultValues={{ reason: '' }}
      save={change.mutateAsync}
      onClose={onClose}
    >
      {(field) => (
        <>
          {children}
          <FormField label={isOptional ? 'Reason, if there is one' : 'Reason'} rows={2} {...field('reason')} />
        </>
      )}
    </FormDialog>
  );
}
