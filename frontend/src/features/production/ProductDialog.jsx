import { useNavigate } from 'react-router';

import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { useAdd, useEdit } from '../../lib/records.js';
import { toFormValues } from '../masterdata/schemas.js';
import { productSchema } from './schemas.js';

/** Edits a product, or adds one and opens its page, where its BOM is written. */
export default function ProductDialog({ product, onClose }) {
  const navigate = useNavigate();
  const add = useAdd('/products');
  const edit = useEdit(`/products/${product?.product_id}`);

  async function create(values) {
    const { data } = await add.mutateAsync(values);
    navigate(`/production/products/${data.product_id}`);
  }

  return (
    <FormDialog
      title={product ? 'Edit product' : 'Add product'}
      confirm={product ? 'Save changes' : 'Add product'}
      schema={productSchema}
      defaultValues={toFormValues(product, ['product_code', 'product_name'])}
      save={product ? edit.mutateAsync : create}
      onlyChanges={Boolean(product)}
      onClose={onClose}
    >
      {(field) => (
        <>
          <FormField label="Code" autoComplete="off" hint="Such as KRS-MB-50" {...field('product_code')} />
          <FormField label="Name" autoComplete="off" {...field('product_name')} />
        </>
      )}
    </FormDialog>
  );
}
