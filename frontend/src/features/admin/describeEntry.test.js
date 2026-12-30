import { describeChanges, describeEntry } from './describeEntry.js';

test('says what happened in words', () => {
  const entry = { entity_type: 'user', action: 'deactivated', entity_id: '4', entity_name: 'Asha Patil' };
  expect(describeEntry(entry)).toBe('Deactivated user Asha Patil');
});

test('names stock actions', () => {
  const entry = { entity_type: 'stock', action: 'transferred', entity_name: 'BRG-6205 from WH-FAST to WH-PROD' };
  expect(describeEntry(entry)).toBe('Moved stock BRG-6205 from WH-FAST to WH-PROD');
});

test('still shows actions that later phases add', () => {
  expect(describeEntry({ entity_type: 'goods_receipt', action: 'signed_off', entity_id: '9', entity_name: null })).toBe(
    'signed off goods receipt 9',
  );
});

test('lists what changed and leaves out what did not', () => {
  expect(describeChanges({ before_data: { name: 'Old' }, after_data: { name: 'New' } })).toEqual([
    'name: Old → New',
  ]);
  expect(describeChanges({ before_data: { removed: [] }, after_data: { added: ['a', 'b'] } })).toEqual([
    'added: a, b',
  ]);
  expect(
    describeChanges({ before_data: { reorder_level: null }, after_data: { reorder_level: '50' } }),
  ).toEqual(['reorder level: empty → 50']);
  expect(describeChanges({ before_data: null, after_data: null })).toEqual([]);
});
