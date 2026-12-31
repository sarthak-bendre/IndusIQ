import { usualPeriods } from './usePeriod.js';

const period = (label, end) => {
  const { from, to } = usualPeriods(end).find((usual) => usual.label === label);
  return `${from} to ${to}`;
};

test('periods start on the first of a month, also across a new year', () => {
  expect(period('Six months', '2026-12-30')).toBe('2026-07-01 to 2026-12-30');
  expect(period('Six months', '2027-02-14')).toBe('2026-09-01 to 2027-02-14');
  expect(period('This month', '2027-01-01')).toBe('2027-01-01 to 2027-01-01');
  expect(period('Twelve months', '2026-12-30')).toBe('2026-01-01 to 2026-12-30');
});

test('last month is a whole month, however long it was', () => {
  expect(period('Last month', '2026-12-30')).toBe('2026-11-01 to 2026-11-30');
  expect(period('Last month', '2027-01-31')).toBe('2026-12-01 to 2026-12-31');
  expect(period('Last month', '2028-03-31')).toBe('2028-02-01 to 2028-02-29');
});
