import Button from '../../components/Button.jsx';
import DetailList from '../../components/DetailList.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { formatDays, formatQuantity } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';
import { useRequest } from '../procurement/useRequest.js';
import { describeRequest, explainPoint, isSuggested } from './reorderRules.js';

/** On a material's page: the whole calculation, whether it is time to reorder or not. */
export default function MaterialReorder({ material }) {
  const { data: advice, error } = useRecord(`/analytics/reorder/${material.material_id}`);
  const request = useRequest();
  // Nobody buys a deactivated material again.
  if (!material.is_active) return null;
  const quantity = (value) => formatQuantity(value, material.unit);

  return (
    <section className="max-w-prose">
      <h2 className="wide-heading mb-4 text-2xl">When to reorder</h2>
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {advice && (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
            <Verdict advice={advice} quantity={quantity} />
            {request && isSuggested(advice) && (
              <Button look="secondary" onClick={() => request(describeRequest([advice]))}>
                Request {quantity(advice.suggested_quantity)}
              </Button>
            )}
          </div>
          <DetailList
            details={[
              [
                'Average use',
                Number(advice.used_quantity)
                  ? `${quantity(advice.daily_use)} a day: ${quantity(advice.used_quantity)} in ` +
                    formatDays(advice.days_counted)
                  : `Nothing in the last ${formatDays(advice.days_counted)}`,
              ],
              [
                'Delivery time',
                advice.supplier_name && `${formatDays(advice.lead_time_days)} from ${advice.supplier_name}`,
              ],
              ['Reorder point', `${quantity(advice.reorder_point)}: ${explainPoint(advice)}`],
              [
                'Projected stock',
                `${quantity(advice.projected_quantity)}: ${quantity(advice.on_hand_quantity)} in stock, ` +
                  `${quantity(advice.incoming_quantity)} to come, ` +
                  `${quantity(advice.needed_quantity)} needed by plans`,
              ],
              ['Lasts', advice.days_left === null ? null : formatDays(advice.days_left)],
            ]}
          />
        </>
      )}
    </section>
  );
}

function Verdict({ advice, quantity }) {
  if (!advice.is_due) return <StatusBadge tone="good">Enough for now</StatusBadge>;
  if (isSuggested(advice)) return <StatusBadge tone="waiting">Time to reorder</StatusBadge>;
  return (
    <StatusBadge tone="waiting">
      Time to reorder, and {quantity(advice.requested_quantity)} are already requested
    </StatusBadge>
  );
}
