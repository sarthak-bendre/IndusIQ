import { describeChanges, describeEntry } from './describeEntry.js';

test('says what happened in words', () => {
  const entry = { entity_type: 'user', action: 'deactivated', entity_id: '4', entity_name: 'Asha Rao' };
  expect(describeEntry(entry)).toBe('Deactivated Asha Rao');
});

test('still shows actions that later phases add', () => {
  expect(describeEntry({ entity_type: 'material', action: 'created', entity_id: '9', entity_name: null })).toBe(
    'created material 9',
  );
});

test('lists what changed and leaves out what did not', () => {
  expect(describeChanges({ before_data: { name: 'Old' }, after_data: { name: 'New' } })).toEqual([
    'name: Old → New',
  ]);
  expect(describeChanges({ before_data: { removed: [] }, after_data: { added: ['a', 'b'] } })).toEqual([
    'added: a, b',
  ]);
  expect(describeChanges({ before_data: null, after_data: null })).toEqual([]);
});
