import { useState } from 'react';

import Can from '../../auth/Can.jsx';
import ActiveBadge from '../../components/ActiveBadge.jsx';
import Button from '../../components/Button.jsx';
import { RecordActiveDialog } from './dialogs.jsx';

/**
 * The top of a record's own page: its name and status, and Edit and Deactivate for editors.
 * renderEdit(onClose) returns the edit dialog. It is a function, not a component: a component made
 * while the page renders would be a new one each time, and lose what was typed.
 */
export default function RecordHeader({ title, subtitle, name, path, isActive, permission, renderEdit }) {
  const [dialog, setDialog] = useState(null);
  const close = () => setDialog(null);

  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="wide-heading text-3xl md:text-4xl">{title}</h1>
        {subtitle && <p className="mt-1 text-lg">{subtitle}</p>}
        <div className="mt-3">
          <ActiveBadge isActive={isActive} />
        </div>
      </div>
      <Can permission={permission}>
        <div className="flex gap-3">
          <Button onClick={() => setDialog('edit')}>Edit</Button>
          <Button look="secondary" onClick={() => setDialog('active')}>
            {isActive ? 'Deactivate' : 'Activate'}
          </Button>
        </div>
      </Can>
      {dialog === 'edit' && renderEdit(close)}
      {dialog === 'active' && (
        <RecordActiveDialog name={name} path={path} isActive={isActive} onClose={close} />
      )}
    </div>
  );
}
