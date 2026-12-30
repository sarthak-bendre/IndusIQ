import { z } from 'zod';

import { listedOnce, optional, orEmpty, positiveQuantity, required } from '../../lib/formRules.js';
import { code } from '../masterdata/schemas.js';

const day = z.string().min(1, 'Choose a date');
const percent = orEmpty(
  z
    .string()
    .trim()
    .regex(/^\d{1,3}(\.\d{1,2})?$/, 'Enter a percentage, such as 2.5')
    .refine((text) => Number(text) <= 100, 'Enter 100 or less'),
).transform((text) => text ?? '0');

export const productSchema = z.object({
  product_code: code,
  product_name: required(120, 'Enter a name'),
});

export const bomSchema = z.object({
  effective_from: day,
  note: optional(500),
  items: z
    .array(
      z.object({
        material_id: z.number({ error: 'Choose a material from the list' }),
        quantity_per_unit: positiveQuantity,
        scrap_percent: percent,
      }),
    )
    .superRefine(listedOnce),
});

export const planSchema = z
  .object({
    product_id: z.string().min(1, 'Choose a product').transform(Number),
    planned_quantity: z
      .string()
      .trim()
      .transform((text) => text.replaceAll(',', ''))
      .pipe(z.string().regex(/^[1-9]\d{0,6}$/, 'Enter a whole number, such as 100'))
      .transform(Number)
      .refine((quantity) => quantity <= 1_000_000, 'Enter 1,000,000 or less'),
    start_date: day,
    due_date: day,
    note: optional(500),
  })
  .refine(({ start_date: start, due_date: due }) => due >= start, {
    path: ['due_date'],
    message: 'This is before the start',
  });

// A line without a quantity is not sent. See sendFilledLines.
export const issueSchema = z.object({
  items: z.array(
    z.object({ material_id: z.number(), warehouse_id: z.number(), quantity: orEmpty(positiveQuantity) }),
  ),
});
