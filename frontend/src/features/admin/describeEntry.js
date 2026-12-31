const SENTENCES = {
  'login succeeded': () => 'Signed in',
  'login failed': ({ entity_id: email }) => `Failed sign-in as ${email}`,
  'user signed_out': () => 'Signed out',
  'user session_ended': ({ entity_name: name }) => `Session of ${name} ended for safety`,
  'user password_reset': ({ entity_name: name }) => `Reset the password of ${name}`,
  'role permissions_changed': ({ entity_name: name }) => `Changed what ${name} may do`,
  'approval_rules updated': () => 'Changed the approval rules',
  'settings updated': () => 'Changed the settings',
  'purchase_order sent': ({ entity_name: name }) => `Marked order ${name} as sent`,
  'goods_receipt received': ({ entity_name: name }) => `Recorded delivery ${name}`,
  'goods_receipt inspected': ({ entity_name: name }) => `Inspected delivery ${name}`,
  'production_plan reserved': ({ entity_name: name }) => `Reserved stock for ${name}`,
  'production_plan released': ({ entity_name: name }) => `Released the stock of ${name}`,
  'production_plan issued': ({ entity_name: name }) => `Issued materials for ${name}`,
  'assistant asked': ({ entity_id: topic }) =>
    topic === 'other'
      ? 'Asked the assistant something it does not answer'
      : `Asked the assistant about ${topic.replaceAll('_', ' ')}`,
  'permission denied': ({ entity_id: code }) => `Refused: needs ${code}`,
};
const VERBS = {
  created: 'Added',
  updated: 'Edited',
  activated: 'Activated',
  deactivated: 'Deactivated',
  received: 'Received',
  issued: 'Issued',
  transferred: 'Moved',
  adjusted: 'Corrected',
  submitted: 'Submitted',
  approved: 'Approved',
  rejected: 'Rejected',
  reopened: 'Reopened',
  removed: 'Removed',
  cancelled: 'Cancelled',
  closed: 'Closed',
  confirmed: 'Confirmed',
  started: 'Started',
  completed: 'Completed',
  retired: 'Retired',
};

const words = (name) => (name === 'bom' ? 'BOM' : name.replaceAll('_', ' '));

/** Say what an audit entry records, in words. */
export function describeEntry(entry) {
  const sentence = SENTENCES[`${entry.entity_type} ${entry.action}`];
  if (sentence) return sentence(entry);
  const verb = VERBS[entry.action] ?? words(entry.action);
  return `${verb} ${words(entry.entity_type)} ${entry.entity_name ?? entry.entity_id ?? ''}`.trim();
}

function asText(value) {
  if (value === null) return 'empty';
  return Array.isArray(value) ? value.join(', ') : String(value);
}

/** List the values an entry recorded, such as "name: Old → New". */
export function describeChanges({ before_data: before, after_data: after }) {
  const names = new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})]);
  return [...names]
    .map((name) => [words(name), before?.[name], after?.[name]])
    .filter(([, was, is]) => (was ?? is)?.length !== 0)
    .map(([name, was, is]) => {
      if (was === undefined) return `${name}: ${asText(is)}`;
      if (is === undefined) return `${name}: ${asText(was)}`;
      return `${name}: ${asText(was)} → ${asText(is)}`;
    });
}
