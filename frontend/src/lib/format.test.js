import { formatChange, formatMoney, formatQuantity, oneUnit } from './format.js';

test('money uses Indian grouping and keeps every digit', () => {
  expect(formatMoney('1450')).toBe('₹1,450.00');
  expect(formatMoney('100000')).toBe('₹1,00,000.00');
  expect(formatMoney('0.8525')).toBe('₹0.8525');
  expect(formatMoney('99999999999999.9999')).toBe('₹9,99,99,99,99,99,999.9999');
});

test('quantities show their unit', () => {
  expect(formatQuantity('1000', 'pcs')).toBe('1,000 pcs');
  expect(formatQuantity('0.125', 'kg')).toBe('0.125 kg');
  expect(formatChange('1000', 'pcs')).toBe('+1,000 pcs');
  expect(formatChange('-2.5', 'kg')).toBe('-2.5 kg');
  expect([oneUnit('pcs'), oneUnit('kg')]).toEqual(['piece', 'kg']);
});
