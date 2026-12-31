const time = new Intl.DateTimeFormat('en-IN', { timeStyle: 'medium' });
const dateTime = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'medium' });

const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 4,
});
const quantity = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3 });

/** Takes the API's text, not a JavaScript number, so large amounts stay exact. */
export function formatMoney(value) {
  return rupees.format(value);
}

const wholeRupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
});
const shortRupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  notation: 'compact',
  maximumFractionDigits: 1,
});

/** For totals, where nobody needs the paise: "₹16,77,491". */
export const formatRupees = (value) => wholeRupees.format(value);

/** For the scale of a chart: "₹3.5L" is 3.5 lakh. */
export const formatShortRupees = (value) => shortRupees.format(value);

/** "97.8%". Empty stays empty. */
export const formatPercent = (value) => (value === null ? null : `${Number(value)}%`);

const ONE = { pcs: 'piece', m: 'metre', 'sq m': 'square metre', l: 'litre' };

/** "piece" for pcs, as in "₹180.00 per piece". */
export function oneUnit(unit) {
  return ONE[unit] ?? unit;
}

export function formatQuantity(value, unit) {
  return `${quantity.format(value)} ${unit}`;
}

const change = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 3, signDisplay: 'always' });

/** "+40 pcs" or "-24 pcs". */
export function formatChange(value, unit) {
  return `${change.format(value)} ${unit}`;
}

/** The API sends UTC; people read their own local time. */
export function formatTime(value) {
  return time.format(new Date(value));
}

export function formatDateTime(value) {
  return dateTime.format(new Date(value));
}

const day = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' });

/** A calendar day such as "2027-01-20", which is the same day everywhere. Or the day of a moment. */
export function formatDate(date) {
  return day.format(new Date(date.length === 10 ? `${date}T00:00` : date));
}

const month = new Intl.DateTimeFormat('en-IN', { month: 'short', year: 'numeric' });

/** "Dec 2026" for any day of that month. */
export const formatMonth = (date) => month.format(new Date(`${date}T00:00`));

/** The local calendar day, as a date field needs it: "2026-12-30". */
export function today() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

/** The day before: "2027-01-01" gives "2026-12-31". */
export function dayBefore(day) {
  const date = new Date(day); // Midnight in UTC, whatever the local time zone is.
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

/** So many days from today: "2027-01-05". */
export function daysFromNow(count) {
  const date = new Date(today());
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
}

/** How many days ago a calendar day was. */
export const daysSince = (day) => Math.round((new Date(today()) - new Date(day)) / 86_400_000);

export function formatDays(count) {
  return `${count} ${count === 1 ? 'day' : 'days'}`;
}

/** The moment a local calendar day starts, in UTC. "2026-12-30" plus addDays: 1 is the day's end. */
export function startOfDay(date, addDays = 0) {
  const start = new Date(`${date}T00:00`);
  start.setDate(start.getDate() + addDays);
  return start.toISOString();
}
