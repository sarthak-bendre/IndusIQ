import { z } from 'zod';

import { optional, positiveQuantity, quantity, required } from '../../lib/formRules.js';

const warehouse = z.string().min(1, 'Choose a warehouse').transform(Number);

export const issueSchema = z.object({
  quantity: positiveQuantity,
  reason: required(200, 'Enter a reason'),
  reference: optional(60),
});

export const receiveSchema = issueSchema.extend({
  material_id: z.number({ error: 'Choose a material from the list' }),
  warehouse_id: warehouse,
});

export const transferSchema = issueSchema.extend({ to_warehouse_id: warehouse });

export const countSchema = issueSchema.omit({ quantity: true }).extend({ counted_quantity: quantity });
