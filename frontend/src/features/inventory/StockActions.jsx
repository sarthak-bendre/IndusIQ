import { useState } from 'react';

import RowActions from '../../components/RowActions.jsx';
import { CountDialog, IssueDialog, TransferDialog } from './dialogs.jsx';

const DIALOGS = { Issue: IssueDialog, Transfer: TransferDialog, Count: CountDialog };

/** The buttons for one balance: what one warehouse holds of one material. */
export default function StockActions({ balance }) {
  // Keeps the balance as it was when the dialog opened. A count must be compared with the number
  // the person saw, even if the list behind the dialog reloads.
  const [open, setOpen] = useState(null);
  const Dialog = open && DIALOGS[open.action];
  const isEmpty = Number(balance.quantity_available) === 0;
  const actions = Object.keys(DIALOGS).filter((action) => action === 'Count' || !isEmpty);

  return (
    <>
      <RowActions
        name={`${balance.material_code} in ${balance.warehouse_code}`}
        actions={Object.fromEntries(
          actions.map((action) => [action, () => setOpen({ action, balance })]),
        )}
      />
      {open && <Dialog balance={open.balance} onClose={() => setOpen(null)} />}
    </>
  );
}
