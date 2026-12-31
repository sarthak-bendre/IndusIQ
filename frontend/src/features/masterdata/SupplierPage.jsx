import { useState } from 'react';
import { Link, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Can from '../../auth/Can.jsx';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import RowActions from '../../components/RowActions.jsx';
import { useList, useRecord } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import SupplierScore from '../analytics/SupplierScore.jsx';
import { CAN_VIEW_ORDERS } from '../procurement/access.js';
import { OfferDialog, RecordActiveDialog, SupplierDialog } from './dialogs.jsx';
import { offerColumns } from './offerColumns.jsx';
import RecordHeader from './RecordHeader.jsx';

export default function SupplierPage() {
  const { supplierId } = useParams();
  const { can } = useAuth();
  const path = `/suppliers/${supplierId}`;
  const { data: supplier, error } = useRecord(path);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!supplier) return <p role="status">Loading</p>;

  return (
    <div className="space-y-10">
      <RecordHeader
        title={supplier.name}
        name={supplier.name}
        path={path}
        isActive={supplier.is_active}
        permission="supplier.manage"
        renderEdit={(close) => <SupplierDialog supplier={supplier} onClose={close} />}
      />
      <div className="max-w-prose">
        <DetailList
          details={[
            ['Contact person', supplier.contact_person],
            ['Email', supplier.email],
            ['Phone', supplier.phone],
            ['Address', supplier.address],
            ['Payment terms', supplier.payment_terms],
          ]}
        />
        {can(...CAN_VIEW_ORDERS) && (
          <p className="mt-4">
            <Link
              to={`/procurement/orders?${new URLSearchParams({ search: supplier.name })}`}
              className="text-link"
            >
              Orders from this supplier
            </Link>
          </p>
        )}
      </div>
      <Can permission="supplier.view_scores">
        <SupplierScore path={path} />
      </Can>
      <SupplierMaterials supplier={supplier} path={`${path}/materials`} />
    </div>
  );
}

function SupplierMaterials({ supplier, path }) {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const [dialog, setDialog] = useState(null);
  const offers = useList(path, filters);
  const open = (name, offer) => setDialog({ name, offer });
  const close = () => setDialog(null);
  const seesPrice = can('supplier.view_prices');
  // An offer includes its price, so editing one needs both permissions.
  const canEdit = seesPrice && can('supplier.manage');

  const columns = [
    {
      header: 'Material',
      render: (offer) => (
        <>
          <Link to={`/materials/${offer.material_id}`} className="text-link">
            {offer.material_code}
          </Link>
          <p className="mt-0.5">{offer.material_name}</p>
          {offer.supplier_part_number && (
            <p className="text-sm text-ink-soft">Their number: {offer.supplier_part_number}</p>
          )}
        </>
      ),
    },
    ...offerColumns({ seesPrice }),
    canEdit && {
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (offer) => (
        <RowActions
          name={offer.material_code}
          actions={{
            Edit: () => open('edit', offer),
            [offer.is_active ? 'Deactivate' : 'Activate']: () => open('active', offer),
          }}
        />
      ),
    },
  ].filter(Boolean);

  return (
    <section>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
        <h2 className="wide-heading text-2xl">Materials they sell</h2>
        {canEdit && supplier.is_active && <Button onClick={() => open('edit')}>Add material</Button>}
      </div>
      <DataTable
        label="Materials they sell"
        columns={columns}
        query={offers}
        rowKey={(offer) => offer.material_id}
        emptyText="Nothing yet. Add a material with its price and delivery time."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
      {dialog?.name === 'edit' && (
        <OfferDialog supplier={supplier} offer={dialog.offer} onClose={close} />
      )}
      {dialog?.name === 'active' && (
        <RecordActiveDialog
          name={`${dialog.offer.material_code} from ${supplier.name}`}
          path={`${path}/${dialog.offer.material_id}`}
          isActive={dialog.offer.is_active}
          onClose={close}
        />
      )}
    </section>
  );
}
