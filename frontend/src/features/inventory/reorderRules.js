import { daysFromNow, formatDays, formatQuantity } from '../../lib/format.js';

const number = (value) => formatQuantity(value, '').trim();
// More would not fit into the reason of a requisition.
const MOST_CODES = 10;

/** Whether there is still something to ask for. */
export const isSuggested = (advice) => Number(advice.suggested_quantity) > 0;

/** "20 a day × 5 days + 30 safety stock", or why there is no calculation. */
export function explainPoint(advice) {
  if (advice.is_manual) return 'Typed in on the material';
  const safety = `${number(advice.safety_stock)} safety stock`;
  if (advice.lead_time_days === null) return `${safety}, because no supplier sells it`;
  if (!Number(advice.used_quantity)) return `${safety}, because nothing was used lately`;
  return `${number(advice.daily_use)} a day × ${formatDays(advice.lead_time_days)} + ${safety}`;
}

/** What useRequest needs to fill in a requisition for these suggestions. */
export function describeRequest(suggestions) {
  const codes = suggestions.map(({ material_code: code }) => code);
  const others = codes.length - MOST_CODES;
  const slowest = Math.max(...suggestions.map(({ lead_time_days: days }) => days ?? 0));
  return {
    justification:
      `Reorder point reached: ${codes.slice(0, MOST_CODES).join(', ')}` +
      (others > 0 ? ` and ${others} more` : ''),
    neededBy: daysFromNow(slowest),
    items: suggestions.map((advice) => ({ ...advice, to_request_quantity: advice.suggested_quantity })),
  };
}
