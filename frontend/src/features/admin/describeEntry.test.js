import { describeChanges, describeEntry } from './describeEntry.js';

test('says what happened in words', () => {
  const entry = { entity_type: 'user', action: 'deactivated', entity_id: '4', entity_name: 'Asha Patil' };
  expect(describeEntry(entry)).toBe('Deactivated user Asha Patil');
});

test('names stock actions', () => {
  const entry = { entity_type: 'stock', action: 'transferred', entity_name: 'BRG-6205 from WH-FAST to WH-PROD' };
  expect(describeEntry(entry)).toBe('Moved stock BRG-6205 from WH-FAST to WH-PROD');
});

test('names what happened to orders and deliveries', () => {
  const say = (entity_type, action, entity_name) => describeEntry({ entity_type, action, entity_name });
  expect(say('purchase_order', 'created', 'PO-0008')).toBe('Added purchase order PO-0008');
  expect(say('purchase_order', 'sent', 'PO-0008')).toBe('Marked order PO-0008 as sent');
  expect(say('purchase_order', 'cancelled', 'PO-0008')).toBe('Cancelled purchase order PO-0008');
  expect(say('goods_receipt', 'inspected', 'GR-0031 for PO-0008')).toBe('Inspected delivery GR-0031 for PO-0008');
  expect(say('settings', 'updated', null)).toBe('Changed the settings');
});

test('names what happened to BOMs and production plans', () => {
  const say = (entity_type, action, entity_name) => describeEntry({ entity_type, action, entity_name });
  expect(say('bom', 'retired', 'KRS-MB-50 version 1')).toBe('Retired BOM KRS-MB-50 version 1');
  expect(say('product', 'created', 'KRS-MB-50')).toBe('Added product KRS-MB-50');
  expect(say('production_plan', 'confirmed', 'PP-0007')).toBe('Confirmed production plan PP-0007');
  expect(say('production_plan', 'reserved', 'PP-0007')).toBe('Reserved stock for PP-0007');
  expect(say('production_plan', 'released', 'PP-0007')).toBe('Released the stock of PP-0007');
  expect(say('production_plan', 'issued', 'PP-0007')).toBe('Issued materials for PP-0007');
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

test('names the topic of a question to the assistant', () => {
  const say = (entity_id) => describeEntry({ entity_type: 'assistant', action: 'asked', entity_id });
  expect(say('late_orders')).toBe('Asked the assistant about late orders');
  expect(say('other')).toBe('Asked the assistant something it does not answer');
});
