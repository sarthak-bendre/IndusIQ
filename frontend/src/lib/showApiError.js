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

/**
 * Send only the lines that have a quantity. The API then counts without the empty ones, so put the
 * problems it finds back on the lines they came from.
 */
export async function sendFilledLines(save, values, isWanted = () => true) {
  const filled = values.items
    .map((line, index) => ({ line, index }))
    .filter(({ line, index }) => line.quantity !== null && isWanted(line, index));
  if (filled.length === 0) throw new Error('Enter a quantity for at least one material');
  try {
    return await save({ ...values, items: filled.map(({ line }) => line) });
  } catch (error) {
    const fields = Object.entries(error.fields ?? {}).map(([name, message]) => [
      name.replace(/^items\.(\d+)/, (_, position) => `items.${filled[position].index}`),
      message,
    ]);
    error.fields = Object.fromEntries(fields);
    throw error;
  }
}
