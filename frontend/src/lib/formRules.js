import { z } from 'zod';

// Rules for form fields. The API checks the same ones.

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
export const positiveQuantity = quantity.refine((text) => Number(text) > 0, 'Enter more than 0');
