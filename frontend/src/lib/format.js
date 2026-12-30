const time = new Intl.DateTimeFormat('en-IN', { timeStyle: 'medium' });

/** The API sends UTC; people read their own local time. */
export function formatTime(value) {
  return time.format(new Date(value));
}
