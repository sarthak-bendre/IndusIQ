import { Link, useNavigate, useParams } from 'react-router';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import DataTable from '../../components/DataTable.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import { useList, useRecord } from '../../lib/records.js';
import { useUrlFilters } from '../../lib/useUrlFilters.js';
import RecordHeader from '../masterdata/RecordHeader.jsx';
import { PLAN_COLUMNS } from './PlansPage.jsx';
import ProductDialog from './ProductDialog.jsx';
import { BomStatus, describeDays } from './status.jsx';

const VERSIONS = [
  {
    header: 'Version',
    className: 'whitespace-nowrap',
    render: (bom) => (
      <Link to={`/production/products/${bom.product_id}/boms/${bom.bom_id}`} className="text-link">
        Version {bom.version}
      </Link>
    ),
  },
  { header: 'Applies', className: 'whitespace-nowrap', render: describeDays },
  { header: 'Materials', isNumber: true, render: (bom) => bom.material_count },
  { header: 'What is different', className: 'min-w-44', render: (bom) => bom.note },
  { header: 'Status', className: 'whitespace-nowrap', render: (bom) => <BomStatus bom={bom} /> },
];

export default function ProductPage() {
  const { productId } = useParams();
  const { can } = useAuth();
  const navigate = useNavigate();
  const [filters, setFilters] = useUrlFilters();
  const path = `/products/${productId}`;
  const { data: product, error } = useRecord(path);
  const versions = useList('/production/boms', { product_id: productId, page_size: 100 });
  const plans = useList('/production/plans', { ...filters, product_id: productId, page_size: 10 });

  if (error) return <ErrorMessage>{error.message}</ErrorMessage>;
  if (!product) return <p role="status">Loading</p>;

  const mayWrite = can('production.manage') && product.is_active;
  const hasDraft = versions.data?.items.some(({ status }) => status === 'draft');

  return (
    <div className="space-y-10">
      <RecordHeader
        title={product.product_code}
        subtitle={product.product_name}
        name={product.product_code}
        path={path}
        isActive={product.is_active}
        permission="production.manage"
        renderEdit={(close) => <ProductDialog product={product} onClose={close} />}
      />
      <section>
        <SectionHeading title="BOM versions">
          {mayWrite && versions.data && !hasDraft && (
            <Button look="secondary" onClick={() => navigate('boms/new')}>
              New BOM version
            </Button>
          )}
        </SectionHeading>
        <DataTable
          label="BOM versions"
          columns={VERSIONS}
          query={versions}
          rowKey={(bom) => bom.bom_id}
          emptyText="No BOM yet. It lists the materials for one piece, and every plan needs it."
        />
      </section>
      <section>
        <SectionHeading title="Production plans">
          {mayWrite && (
            <Button look="secondary" onClick={() => navigate(`/production/plans/new?product=${productId}`)}>
              New plan
            </Button>
          )}
        </SectionHeading>
        <DataTable
          label="Production plans"
          columns={PLAN_COLUMNS}
          query={plans}
          rowKey={(plan) => plan.plan_id}
          emptyText="No plans for this product yet."
          onPageChange={(page) => setFilters({ page: String(page) })}
        />
      </section>
    </div>
  );
}

function SectionHeading({ title, children }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
      <h2 className="wide-heading text-2xl">{title}</h2>
      {children}
    </div>
  );
}
