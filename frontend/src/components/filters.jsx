import { useEffect, useState } from 'react';

import FormField from './FormField.jsx';

/** Searches shortly after typing stops, not on every key. */
export function SearchBox({ label, value = '', onSearch }) {
  const [text, setText] = useState(value);

  useEffect(() => {
    if (text === value) return undefined;
    const timer = setTimeout(() => onSearch(text), 300);
    return () => clearTimeout(timer);
  });

  return (
    <FormField
      label={label}
      type="search"
      maxLength={120}
      value={text}
      onChange={(event) => setText(event.target.value)}
    />
  );
}

export function StatusFilter({ value = '', onChange }) {
  return (
    <FormField
      label="Status"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      options={[
        { value: '', label: 'All' },
        { value: 'true', label: 'Active' },
        { value: 'false', label: 'Deactivated' },
      ]}
    />
  );
}

/** Choices for a filter by status. statuses: { draft: { label: 'Draft' }, ... } */
export const statusOptions = (statuses) => [
  { value: '', label: 'All' },
  ...Object.entries(statuses).map(([value, { label }]) => ({ value, label })),
];
