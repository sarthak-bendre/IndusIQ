/**
 * Put each problem the API found next to its field, or above the form if it has none. The API names
 * a field in a list "items.0.quantity", the same as the form does.
 */
export function showApiError(error, setError, fieldNames) {
  const problems = Object.entries(error.fields ?? {}).filter(
    // "items" alone is about the whole list, which has no field of its own.
    ([name]) => fieldNames.includes(name.split('.')[0]) && name !== 'items',
  );
  problems.forEach(([name, message], index) =>
    setError(name, { message }, { shouldFocus: index === 0 }),
  );
  if (problems.length === 0) setError('root', { message: error.message });
}
