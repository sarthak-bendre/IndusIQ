import { Link, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import DataTable from '../../components/DataTable.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import { formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import MaterialReorder from '../inventory/MaterialReorder.jsx';
import MaterialStock from '../inventory/MaterialStock.jsx';
import { CAN_VIEW_SUPPLIERS } from './access.js';
import { MaterialDialog } from './dialogs.jsx';
import { useList, useRecord } from '../../lib/records.js';
import { offerColumns } from './offerColumns.jsx';
import RecordHeader from './RecordHeader.jsx';

export default function MaterialPage() {
  const { materialId } = useParams();
  const { can } = useAuth();
  const path = `/materials/${materialId}`;
  const { data: material, error } = useRecord(path);

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!material) return <p role="status">Loading</p>;

  return (
    <div className="space-y-10">
      <RecordHeader
        title={material.material_code}
        subtitle={material.material_name}
        name={material.material_code}
        path={path}
        isActive={material.is_active}
        permission="material.manage"
        renderEdit={(close) => <MaterialDialog material={material} onClose={close} />}
      />
      <div className="max-w-prose">
        <DetailList
          details={[
            ['Category', material.category],
            [
              'Standard cost',
              material.standard_cost && `${formatMoney(material.standard_cost)} per ${oneUnit(material.unit)}`,
            ],
            ['Safety stock', formatQuantity(material.safety_stock, material.unit)],
            [
              'Reorder level',
              material.reorder_level
                ? formatQuantity(material.reorder_level, material.unit)
                : 'Calculated from usage and delivery time',
            ],
          ]}
        />
      </div>
      {can('stock.view') && <MaterialStock material={material} />}
      {can('stock.view') && <MaterialReorder material={material} />}
      {can(...CAN_VIEW_SUPPLIERS) && <MaterialSuppliers path={`${path}/suppliers`} />}
    </div>
  );
}

function MaterialSuppliers({ path }) {
  const { can } = useAuth();
  const [filters, setFilters] = useUrlFilters();
  const offers = useList(path, filters);

  return (
    <section>
      <h2 className="wide-heading mb-4 text-2xl">Suppliers</h2>
      <DataTable
        label="Suppliers of this material"
        columns={[
          {
            header: 'Supplier',
            render: (offer) => (
              <Link to={`/suppliers/${offer.supplier_id}`} className="text-link">
                {offer.supplier_name}
              </Link>
            ),
          },
          ...offerColumns({ seesPrice: can('supplier.view_prices') }),
        ]}
        query={offers}
        rowKey={(offer) => offer.supplier_id}
        emptyText="No supplier sells this yet. Add it from the supplier's page."
        onPageChange={(page) => setFilters({ page: String(page) })}
      />
    </section>
  );
}
