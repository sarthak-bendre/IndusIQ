import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import Button from '../../components/Button.jsx';
import ConfirmDialog from '../../components/ConfirmDialog.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import Table from '../../components/Table.jsx';
import { formatDate, formatDateTime, formatQuantity } from '../../lib/format.js';
import { useAdd, useRecord } from '../../lib/records.js';
import { MATERIAL } from './shortageColumns.jsx';
import { BomStatus, describeDays } from './status.jsx';

const LINES = [
  {
    ...MATERIAL,
    render: (item) => (
      <>
        {MATERIAL.render(item)}
        {!item.material_is_active && <p className="text-sm font-medium text-error">Deactivated</p>}
      </>
    ),
  },
  {
    header: 'For one piece',
    isNumber: true,
    render: (item) => formatQuantity(item.quantity_per_unit, item.unit),
  },
  {
    header: 'Extra for scrap',
    isNumber: true,
    render: ({ scrap_percent: scrap }) => (Number(scrap) ? `${scrap}%` : 'None'),
  },
];

export default function BomPage() {
  const { bomId } = useParams();
  const path = `/production/boms/${bomId}`;
  const { data: bom, error } = useRecord(path);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!bom) return <p role="status">Loading</p>;

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="wide-heading text-3xl md:text-4xl">BOM version {bom.version}</h1>
          <p className="mt-1 text-lg">
            <Link to={`/production/products/${bom.product_id}`} className="text-link">
              {bom.product_code}
            </Link>{' '}
            {bom.product_name}
          </p>
          <div className="mt-3">
            <BomStatus bom={bom} />
          </div>
        </div>
        <Actions bom={bom} path={path} />
      </div>
      <div className="max-w-prose">
        <DetailList
          details={[
            ['Applies', describeDays(bom)],
            ['What is different', bom.note],
            ['Written by', `${bom.created_by_name}, ${formatDateTime(bom.created_at)}`],
          ]}
        />
      </div>
      <section>
        <h2 className="wide-heading mb-4 text-2xl">Materials</h2>
        <Table label="Materials" columns={LINES} rows={bom.items} rowKey={(item) => item.material_id} />
      </section>
    </div>
  );
}

function Actions({ bom, path }) {
  const navigate = useNavigate();
  const [dialog, setDialog] = useState(null);
  // Keeps the revision that was on screen, so nobody activates something they have not seen.
  const open = (Dialog) => setDialog({ Dialog, bom });
  const may = (action) => bom.actions.includes(action);

  return (
    <div className="flex flex-wrap gap-3">
      {may('activate') && <Button onClick={() => open(ActivateDialog)}>Activate</Button>}
      {may('edit') && (
        <Button look="secondary" onClick={() => navigate('edit')}>
          Edit
        </Button>
      )}
      {may('retire') && (
        <Button look="secondary" onClick={() => open(RetireDialog)}>
          Retire
        </Button>
      )}
      {dialog && <dialog.Dialog bom={dialog.bom} path={path} onClose={() => setDialog(null)} />}
    </div>
  );
}

function ActivateDialog({ bom, path, onClose }) {
  const activate = useAdd(`${path}/activate`);
  return (
    <ConfirmDialog
      title={`Activate version ${bom.version}?`}
      confirm="Activate"
      change={activate}
      value={{ revision: bom.revision }}
      onClose={onClose}
    >
      <p>
        Plans that start on {formatDate(bom.effective_from)} or later will use it. The version before it ends
        the day before.
      </p>
      <p>It cannot be changed afterwards. For the next change, make a new version.</p>
    </ConfirmDialog>
  );
}

function RetireDialog({ bom, path, onClose }) {
  const retire = useAdd(`${path}/retire`);
  return (
    <ConfirmDialog title={`Retire version ${bom.version}?`} confirm="Retire" change={retire} onClose={onClose}>
      <p>
        New plans can no longer use it. Until another version applies, plans for {bom.product_code} cannot be
        confirmed.
      </p>
      <p>Plans that are already confirmed keep it.</p>
    </ConfirmDialog>
  );
}
