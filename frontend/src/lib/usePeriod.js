import { today } from './format.js';
import { useUrlFilters } from './useUrlFilters.js';

/** The first or last day of a month, so many months before the given day. */
function edgeOfMonth(day, monthsBefore, isEnd) {
  const [year, month] = day.split('-').map(Number);
  return new Date(Date.UTC(year, month - 1 - monthsBefore + (isEnd ? 1 : 0), isEnd ? 0 : 1))
    .toISOString()
    .slice(0, 10);
}

/** Periods to choose from. All but one end today. */
export function usualPeriods(end = today()) {
  const since = (months) => ({ from: edgeOfMonth(end, months), to: end });
  return [
    { label: 'Six months', ...since(5) },
    { label: 'This month', ...since(0) },
    { label: 'Last month', from: edgeOfMonth(end, 1), to: edgeOfMonth(end, 1, true) },
    { label: 'Three months', ...since(2) },
    { label: 'Twelve months', ...since(11) },
  ];
}

/**
 * The dates of a report, kept in the URL. Without any, the last six months.
 * Returns { period: { from, to }, search: '?from=...' for links to other reports, filters, setFilters }
 */
export function usePeriod() {
  const [filters, setFilters] = useUrlFilters();
  const [{ from, to }] = usualPeriods();
  const period = { from: filters.from ?? from, to: filters.to ?? to };
  return { period, search: `?${new URLSearchParams(period)}`, filters, setFilters };
}
