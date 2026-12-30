import { z } from 'zod';

import { optional, orEmpty, positiveMoney, positiveQuantity, quantity, required } from '../../lib/formRules.js';

const id = (message) => z.string().min(1, message).transform(Number);
const day = z.string().min(1, 'Choose a date');

// A line without a quantity is not sent. See sendFilledLines.
const mayStayEmpty = orEmpty(positiveQuantity);

export const orderSchema = z.object({
  supplier_id: id('Choose a supplier'),
  warehouse_id: id('Choose a warehouse'),
  expected_date: day,
  note: optional(500),
  items: z.array(
    z.object({ req_item_id: z.number(), quantity: mayStayEmpty, unit_price: positiveMoney }),
  ),
});

export const deliverySchema = z.object({
  warehouse_id: id('Choose a warehouse'),
  received_on: day,
  delivery_note: optional(60),
  items: z.array(z.object({ po_item_id: z.number(), quantity: mayStayEmpty })),
});

export const inspectionSchema = z.object({
  items: z.array(
    z
      .object({
        receipt_item_id: z.number(),
        arrived: z.string(),
        accepted_quantity: quantity,
        reason: optional(200),
      })
      .superRefine(({ arrived, accepted_quantity: accepted, reason }, context) => {
        const say = (field, message) => context.addIssue({ code: 'custom', path: [field], message });
        if (Number(accepted) > Number(arrived)) say('accepted_quantity', 'More than what arrived');
        if (Number(accepted) < Number(arrived) && !reason) say('reason', 'Say what is wrong with them');
      }),
  ),
});

export const reasonSchema = z.object({ reason: required(500, 'Say why, so that others understand it later') });
export const optionalReasonSchema = z.object({ reason: optional(500) });
