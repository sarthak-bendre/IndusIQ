import { z } from 'zod';

// Rules for form fields. The API checks the same ones.

/** The same rule, but an empty field is fine and becomes null. */
export const orEmpty = (rule) =>
  z.string().transform((text, context) => {
    if (!text.trim()) return null;
    const result = rule.safeParse(text);
    if (result.success) return result.data;
    context.addIssue({ code: 'custom', message: result.error.issues[0].message });
    return z.NEVER;
  });

export const required = (max, message) =>
  z.string().trim().min(1, message).max(max, `Use at most ${max} characters`);

export const optional = (max) =>
  z
    .string()
    .trim()
    .max(max, `Use at most ${max} characters`)
    .transform((text) => text || null);

/** Stays text all the way to the API, so no digit is lost. Accepts 1,450.50. */
const decimal = (places, message) =>
  z
    .string()
    .trim()
    .transform((text) => text.replaceAll(',', ''))
    .pipe(
      z.string().regex(new RegExp(`^\\d{1,14}(\\.\\d{1,${places}})?$`), message),
    );

export const money = decimal(4, 'Enter an amount, such as 180.50');
export const quantity = decimal(3, 'Enter a quantity, such as 30');
export const positiveMoney = money.refine((text) => Number(text) > 0, 'Enter more than 0');
export const positiveQuantity = quantity.refine((text) => Number(text) > 0, 'Enter more than 0');

export const leadTime = z
  .string()
  .trim()
  .regex(/^\d{1,3}$/, 'Enter whole days, such as 5')
  .transform(Number)
  .refine((days) => days <= 730, 'Enter 730 days or less');

/** Whole days, as a number. */
export const days = (least, most) =>
  z
    .string()
    .trim()
    .regex(/^\d{1,4}$/, 'Enter whole days, such as 30')
    .transform(Number)
    .refine((count) => count >= least && count <= most, `Enter ${least} to ${most} days`);

/** For superRefine on a list of lines: each material at most once. */
export function listedOnce(items, context) {
  items.forEach(({ material_id: id }, index) => {
    if (items.findIndex((other) => other.material_id === id) < index) {
      const message = 'This material is already on the list';
      context.addIssue({ code: 'custom', path: [index, 'material_id'], message });
    }
  });
}
