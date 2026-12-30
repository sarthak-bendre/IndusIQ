import { z } from 'zod';

// The API checks the same rules. Checking here too gives an answer before sending.

/** Must match Unit in the API's schemas/master_data.py. */
export const UNITS = [
  { value: 'pcs', label: 'Pieces (pcs)' },
  { value: 'set', label: 'Sets (set)' },
  { value: 'kg', label: 'Kilograms (kg)' },
  { value: 'm', label: 'Metres (m)' },
  { value: 'sq m', label: 'Square metres (sq m)' },
  { value: 'l', label: 'Litres (l)' },
];

const required = (max, message) =>
  z.string().trim().min(1, message).max(max, `Use at most ${max} characters`);

const optional = (max) =>
  z
    .string()
    .trim()
    .max(max, `Use at most ${max} characters`)
    .transform((text) => text || null);

const code = required(40, 'Enter a code')
  .toUpperCase()
  .regex(/^[A-Z0-9][A-Z0-9._/-]*$/, 'Use letters, digits, and - . _ / only');

/** Stays text all the way to the API, so no digit is lost. Accepts 1,450.50. */
const decimal = (places, message) =>
  z
    .string()
    .trim()
    .transform((text) => text.replaceAll(',', ''))
    .pipe(
      z.string().regex(new RegExp(`^\\d{1,14}(\\.\\d{1,${places}})?$`), message),
    );

const money = decimal(4, 'Enter an amount, such as 180.50');
const quantity = decimal(3, 'Enter a quantity, such as 30');
const positiveQuantity = quantity.refine((text) => Number(text) > 0, 'Enter more than 0');

export const materialSchema = z.object({
  material_code: code,
  material_name: required(120, 'Enter a name'),
  category: required(60, 'Enter a category'),
  unit: z.string().min(1, 'Choose a unit'),
  standard_cost: money,
  safety_stock: quantity,
  reorder_level: z.union([z.literal('').transform(() => null), quantity]),
});

export const warehouseSchema = z.object({
  warehouse_code: code,
  warehouse_name: required(120, 'Enter a name'),
  location: optional(200),
});

export const supplierSchema = z.object({
  name: required(120, 'Enter a name'),
  contact_person: optional(120),
  email: z.union([
    z.literal('').transform(() => null),
    z
      .string()
      .trim()
      .max(254, 'Use at most 254 characters')
      .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, 'Enter an email address, such as name@company.com'),
  ]),
  phone: optional(40),
  address: optional(300),
  payment_terms: optional(120),
});

export const editOfferSchema = z.object({
  supplier_part_number: optional(60),
  unit_price: money,
  lead_time_days: z
    .string()
    .trim()
    .regex(/^\d{1,3}$/, 'Enter whole days, such as 5')
    .transform(Number)
    .refine((days) => days <= 730, 'Enter 730 days or less'),
  min_order_quantity: positiveQuantity,
  pack_size: positiveQuantity,
});

export const newOfferSchema = editOfferSchema.extend({
  material_id: z.number({ error: 'Choose a material from the list' }),
});

/** Form fields hold text, so turn null into an empty field and numbers into text. */
export function toFormValues(record, names) {
  return Object.fromEntries(names.map((name) => [name, String(record?.[name] ?? '')]));
}
