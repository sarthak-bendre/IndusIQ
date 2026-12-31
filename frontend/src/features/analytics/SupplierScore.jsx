import { Link } from 'react-router';

import ErrorMessage from '../../components/ErrorMessage.jsx';
import DetailList from '../../components/DetailList.jsx';
import { formatDate } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';
import { PARTS } from './scoreParts.js';

/** The score of the last six months, on the supplier's own page. path: '/suppliers/3' */
export default function SupplierScore({ path }) {
  const { data, error } = useRecord(`${path}/performance`);

  return (
    <section className="max-w-prose">
      <h2 className="wide-heading mb-3 text-2xl">Score</h2>
      {error && <ErrorMessage>{error.message}</ErrorMessage>}
      {data && (
        <>
          <p className="mb-3">
            {data.score === null ? (
              `Too few orders for a score. It takes ${data.orders_needed} that were due.`
            ) : (
              <>
                <span className="wide-heading text-4xl proportional-nums">{Number(data.score)}</span>
                <span className="ml-2 text-ink-soft">out of 100</span>
              </>
            )}
          </p>
          <DetailList
            details={PARTS.map(({ name, label }) => [
              label,
              data[name] === null ? 'No data' : Number(data[name]),
            ])}
          />
          <p className="mt-3 text-ink-soft">
            {`${data.orders_on_time} of ${data.orders_due} orders on time, `}
            {`${formatDate(data.from_date)} to ${formatDate(data.to_date)}. `}
            <Link to={`/analytics${path}`} className="text-link">
              See the orders and deliveries behind it
            </Link>
          </p>
        </>
      )}
    </section>
  );
}
