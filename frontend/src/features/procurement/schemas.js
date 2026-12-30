import { z } from 'zod';

import {
  leadTime,
  optional,
  orEmpty,
  positiveMoney,
  positiveQuantity,
  required,
} from '../../lib/formRules.js';

const optionalDate = z.string().transform((date) => date || null);
const optionalId = z.string().transform((id) => (id ? Number(id) : null));

export const requisitionSchema = z.object({
  justification: required(500, 'Say why this is needed'),
  needed_by: optionalDate,
  items: z
    .array(
      z.object({
        material_id: z.number({ error: 'Choose a material from the list' }),
        quantity: positiveQuantity,
        preferred_supplier_id: optionalId,
        estimated_unit_price: orEmpty(positiveMoney),
      }),
    )
    .superRefine((items, context) => {
      items.forEach(({ material_id: id }, index) => {
        if (items.findIndex((other) => other.material_id === id) < index) {
          const message = 'This material is already on the list';
          context.addIssue({ code: 'custom', path: [index, 'material_id'], message });
        }
      });
    }),
});

export const quotationSchema = z.object({
  unit_price: positiveMoney,
  lead_time_days: leadTime,
  min_order_quantity: positiveQuantity,
  reference: optional(60),
  valid_until: optionalDate,
});

export const newQuotationSchema = quotationSchema.extend({
  supplier_id: z.string().min(1, 'Choose a supplier').transform(Number),
});

export const approveSchema = z.object({ comment: optional(500) });
export const rejectSchema = z.object({ comment: required(500, 'Say why, so it can be corrected') });
