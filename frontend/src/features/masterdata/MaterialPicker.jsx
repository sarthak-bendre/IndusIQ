import { useEffect, useState } from 'react';

import FormField from '../../components/FormField.jsx';
import { useList } from '../../lib/records.js';

/** Type part of a code or name, then choose. Gives onPick the material, or null until one matches. */
export default function MaterialPicker({ error, onPick, initialText = '', autoFocus }) {
  const [text, setText] = useState(initialText);
  const { data } = useList('/materials', { search: text, is_active: true, page_size: 20 });
  const found = data?.items ?? [];
  const chosen = found.find(({ material_code: code }) => code === text.trim().toUpperCase()) ?? null;
  const chosenId = chosen?.material_id;

  // Not in onChange: the search may answer after a whole code was typed or pasted.
  useEffect(() => {
    onPick(chosen);
  }, [chosenId]);

  return (
    <FormField
      label="Material"
      autoComplete="off"
      autoFocus={autoFocus}
      hint={chosen ? chosen.material_name : 'Type part of the code or name, then choose from the list'}
      suggestions={found.map(({ material_code: value, material_name: label }) => ({ value, label }))}
      value={text}
      onChange={(event) => setText(event.target.value)}
      error={error}
    />
  );
}
