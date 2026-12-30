import { z } from 'zod';

// The API checks the same rules. Checking here too gives an answer before sending.
const password = z
  .string()
  .min(12, 'Use at least 12 characters')
  .max(128, 'Use at most 128 characters');

export const editUserSchema = z.object({
  name: z.string().trim().min(1, 'Enter a name').max(120, 'Use at most 120 characters'),
  email: z
    .string()
    .trim()
    .max(254, 'Use at most 254 characters')
    .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, 'Enter an email address, such as name@company.com'),
  role_id: z.coerce.number().int().min(1, 'Choose a role'),
});

export const newUserSchema = editUserSchema.extend({ password });

export const passwordSchema = z.object({ password });
