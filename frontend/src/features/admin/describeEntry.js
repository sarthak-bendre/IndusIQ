const SENTENCES = {
  'login succeeded': () => 'Signed in',
  'login failed': ({ entity_id: email }) => `Failed sign-in as ${email}`,
  'user signed_out': () => 'Signed out',
  'user session_ended': ({ entity_name: name }) => `Session of ${name} ended for safety`,
  'user created': ({ entity_name: name }) => `Added user ${name}`,
  'user updated': ({ entity_name: name }) => `Edited user ${name}`,
  'user activated': ({ entity_name: name }) => `Activated ${name}`,
  'user deactivated': ({ entity_name: name }) => `Deactivated ${name}`,
  'user password_reset': ({ entity_name: name }) => `Reset the password of ${name}`,
  'role permissions_changed': ({ entity_name: name }) => `Changed what ${name} may do`,
  'permission denied': ({ entity_id: code }) => `Refused: needs ${code}`,
};

/** Say what an audit entry records, in words. */
export function describeEntry(entry) {
  const sentence = SENTENCES[`${entry.entity_type} ${entry.action}`];
  if (sentence) return sentence(entry);
  return `${entry.action} ${entry.entity_type} ${entry.entity_name ?? entry.entity_id ?? ''}`.trim();
}

const asText = (value) => (Array.isArray(value) ? value.join(', ') : String(value));

/** List the values an entry recorded, such as "name: Old → New". */
export function describeChanges({ before_data: before, after_data: after }) {
  const names = new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})]);
  return [...names]
    .map((name) => [name, before?.[name], after?.[name]])
    .filter(([, was, is]) => (was ?? is)?.length !== 0)
    .map(([name, was, is]) => {
      if (was === undefined) return `${name}: ${asText(is)}`;
      if (is === undefined) return `${name}: ${asText(was)}`;
      return `${name}: ${asText(was)} → ${asText(is)}`;
    });
}
