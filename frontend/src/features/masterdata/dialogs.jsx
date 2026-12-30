import { useEffect, useState } from 'react';

import ActiveDialog from '../../components/ActiveDialog.jsx';
import FormDialog from '../../components/FormDialog.jsx';
import FormField from '../../components/FormField.jsx';
import { oneUnit } from '../../lib/format.js';
import { useAdd, useEdit, useList, useRecord, useSetActive } from './hooks.js';
import {
  editOfferSchema,
  materialSchema,
  newOfferSchema,
  supplierSchema,
  toFormValues,
  UNITS,
  warehouseSchema,
} from './schemas.js';

/** Adds a record to `path`, or edits the record at `path`. */
function RecordDialog({ noun, path, record, schema, defaultValues, onClose, children }) {
  const add = useAdd(path);
  const edit = useEdit(path);
  return (
    <FormDialog
      title={record ? `Edit ${noun}` : `Add ${noun}`}
      confirm={record ? 'Save changes' : `Add ${noun}`}
      schema={schema}
      defaultValues={defaultValues}
      save={record ? edit.mutateAsync : add.mutateAsync}
      onlyChanges={Boolean(record)}
      onClose={onClose}
    >
      {children}
    </FormDialog>
  );
}

export function MaterialDialog({ material, onClose }) {
  const { data: categories = [] } = useRecord('/materials/categories');
  const defaults = toFormValues(material, Object.keys(materialSchema.shape));

  return (
    <RecordDialog
      noun="material"
      path={material ? `/materials/${material.material_id}` : '/materials'}
      record={material}
      schema={materialSchema}
      defaultValues={material ? defaults : { ...defaults, unit: 'pcs', safety_stock: '0' }}
      onClose={onClose}
    >
      {(field) => (
        <>
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Code" autoComplete="off" hint="Such as BRG-6205" {...field('material_code')} />
            <FormField
              label="Category"
              hint="Choose one or type a new one"
              suggestions={categories.map((value) => ({ value }))}
              {...field('category')}
            />
          </div>
          <FormField label="Name" autoComplete="off" {...field('material_name')} />
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Unit" options={UNITS} {...field('unit')} />
            <FormField label="Standard cost, ₹" inputMode="decimal" {...field('standard_cost')} />
            <FormField label="Safety stock" inputMode="decimal" {...field('safety_stock')} />
            <FormField label="Reorder level" inputMode="decimal" {...field('reorder_level')} />
          </div>
          <p className="text-sm text-ink-soft">
            Leave the reorder level empty to let IndusIQ calculate it from usage and delivery time.
          </p>
        </>
      )}
    </RecordDialog>
  );
}

export function WarehouseDialog({ warehouse, onClose }) {
  return (
    <RecordDialog
      noun="warehouse"
      path={warehouse ? `/warehouses/${warehouse.warehouse_id}` : '/warehouses'}
      record={warehouse}
      schema={warehouseSchema}
      defaultValues={toFormValues(warehouse, Object.keys(warehouseSchema.shape))}
      onClose={onClose}
    >
      {(field) => (
        <>
          <FormField label="Code" autoComplete="off" hint="Such as WH-MAIN" {...field('warehouse_code')} />
          <FormField label="Name" autoComplete="off" {...field('warehouse_name')} />
          <FormField label="Location" autoComplete="off" {...field('location')} />
        </>
      )}
    </RecordDialog>
  );
}

export function SupplierDialog({ supplier, onClose }) {
  return (
    <RecordDialog
      noun="supplier"
      path={supplier ? `/suppliers/${supplier.supplier_id}` : '/suppliers'}
      record={supplier}
      schema={supplierSchema}
      defaultValues={toFormValues(supplier, Object.keys(supplierSchema.shape))}
      onClose={onClose}
    >
      {(field) => (
        <>
          <FormField label="Name" autoComplete="off" {...field('name')} />
          <FormField label="Contact person" autoComplete="off" {...field('contact_person')} />
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Email" type="email" autoComplete="off" {...field('email')} />
            <FormField label="Phone" type="tel" autoComplete="off" {...field('phone')} />
          </div>
          <FormField label="Address" autoComplete="off" {...field('address')} />
          <FormField
            label="Payment terms"
            autoComplete="off"
            hint="Such as 30 days from invoice"
            {...field('payment_terms')}
          />
        </>
      )}
    </RecordDialog>
  );
}

/** Adds a material to a supplier, or edits the supplier's offer for it. */
export function OfferDialog({ supplier, offer, onClose }) {
  const [material, setMaterial] = useState(offer);
  const path = `/suppliers/${supplier.supplier_id}/materials`;
  const defaults = toFormValues(offer, Object.keys(editOfferSchema.shape));
  const perUnit = material ? ` per ${oneUnit(material.unit)}` : '';

  return (
    <RecordDialog
      noun={offer ? offer.material_code : 'material'}
      path={offer ? `${path}/${offer.material_id}` : path}
      record={offer}
      schema={offer ? editOfferSchema : newOfferSchema}
      defaultValues={
        offer
          ? defaults
          : { ...defaults, material_id: null, min_order_quantity: '1', pack_size: '1' }
      }
      onClose={onClose}
    >
      {(field, setValue) => (
        <>
          {!offer && (
            <MaterialPicker
              error={field('material_id').error}
              onPick={(picked) => {
                setMaterial(picked);
                setValue('material_id', picked?.material_id ?? null, { shouldValidate: Boolean(picked) });
              }}
            />
          )}
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label={`Price, ₹${perUnit}`} inputMode="decimal" {...field('unit_price')} />
            <FormField label="Lead time, days" inputMode="numeric" {...field('lead_time_days')} />
            <FormField
              label="Minimum order"
              inputMode="decimal"
              hint={material?.unit}
              {...field('min_order_quantity')}
            />
            <FormField label="Pack size" inputMode="decimal" hint={material?.unit} {...field('pack_size')} />
          </div>
          <FormField
            label="Supplier's part number"
            autoComplete="off"
            {...field('supplier_part_number')}
          />
        </>
      )}
    </RecordDialog>
  );
}

/** Type part of a code or name, then choose. Gives onPick the material, or null until one matches. */
function MaterialPicker({ error, onPick }) {
  const [text, setText] = useState('');
  const { data } = useList('/materials', { search: text, is_active: true, page_size: 20 });
  const found = data?.items ?? [];
  const chosen = found.find(({ material_code: code }) => code === text.trim().toUpperCase()) ?? null;
  const chosenId = chosen?.material_id;

  // Not in onChange: the search may answer after a whole code was typed or pasted.
  useEffect(() => {
    onPick(chosen);
  }, [chosenId]);

  return (
    <FormField
      label="Material"
      autoComplete="off"
      hint={chosen ? chosen.material_name : 'Type part of the code or name, then choose from the list'}
      suggestions={found.map(({ material_code: value, material_name: label }) => ({ value, label }))}
      value={text}
      onChange={(event) => setText(event.target.value)}
      error={error}
    />
  );
}

export function RecordActiveDialog({ name, path, isActive, onClose }) {
  return (
    <ActiveDialog
      name={name}
      isActive={isActive}
      effect={
        isActive
          ? 'It can no longer be chosen for new work. Its history stays, and you can activate it again.'
          : 'It can be chosen for new work again.'
      }
      change={useSetActive(path)}
      onClose={onClose}
    />
  );
}
