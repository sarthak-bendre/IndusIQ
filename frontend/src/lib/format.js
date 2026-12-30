const time = new Intl.DateTimeFormat('en-IN', { timeStyle: 'medium' });
const dateTime = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'medium' });

/** The API sends UTC; people read their own local time. */
export function formatTime(value) {
  return time.format(new Date(value));
}

export function formatDateTime(value) {
  return dateTime.format(new Date(value));
}

/** The moment a local calendar day starts, in UTC. "2026-12-30" plus addDays: 1 is the day's end. */
export function startOfDay(date, addDays = 0) {
  const start = new Date(`${date}T00:00`);
  start.setDate(start.getDate() + addDays);
  return start.toISOString();
}
