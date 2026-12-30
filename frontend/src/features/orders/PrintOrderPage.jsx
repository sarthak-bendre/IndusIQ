import { useEffect } from 'react';
import { Link, useParams } from 'react-router';

import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import { formatDate, formatMoney, formatQuantity, oneUnit } from '../../lib/format.js';
import { useRecord } from '../../lib/records.js';

/** The order as the supplier gets it. It has no menu around it, so it prints as a clean page. */
export default function PrintOrderPage() {
  const { orderId } = useParams();
  const { data, error } = useRecord(`/procurement/purchase-orders/${orderId}/document`);

  return (
    <div className="min-h-dvh bg-white print:min-h-0">
      <div className="mx-auto max-w-[52rem] px-4 py-8 md:px-10 print:max-w-none print:p-0">
        <div className="mb-8 space-y-4 border-b border-steel pb-6 print:hidden">
          <div className="flex flex-wrap items-center gap-5">
            <Button onClick={() => window.print()}>Print or save as PDF</Button>
            <Link to={`/procurement/orders/${orderId}`} className="text-link">
              Back to the order
            </Link>
          </div>
          {data && !data.buyer.name && (
            <p className="max-w-prose">
              Your company name is missing on this page. An administrator can enter it under Settings.
            </p>
          )}
        </div>
        <ErrorMessage>{error?.message}</ErrorMessage>
        {!data && !error && <p role="status">Loading</p>}
        {data && <Document content={data} />}
      </div>
    </div>
  );
}

function Document({ content: { order, buyer, supplier, deliver_to: deliverTo, payment_terms: terms } }) {
  // Browsers suggest the title as the name of the PDF.
  useEffect(() => {
    const before = document.title;
    document.title = `${order.number} ${supplier.name}`;
    return () => {
      document.title = before;
    };
  }, [order.number, supplier.name]);

  return (
    <article>
      <header className="flex flex-wrap items-start justify-between gap-6 border-b-2 border-ink pb-5">
        <div>
          <p className="wide-heading text-2xl">{buyer.name}</p>
          <p className="mt-1 whitespace-pre-line">{buyer.address}</p>
        </div>
        <div className="text-right">
          <h1 className="text-lg font-semibold">Purchase order</h1>
          <p className="wide-heading text-2xl">{order.number}</p>
          <p className="mt-1">{describeStage(order)}</p>
        </div>
      </header>
      <div className="grid grid-cols-2 gap-8 py-6">
        <Party title="Supplier" party={supplier} />
        <Party title="Deliver to" party={deliverTo}>
          <p className="mt-3">Expected on {formatDate(order.expected_date)}</p>
        </Party>
      </div>
      <table className="w-full text-left">
        <thead className="border-y border-ink">
          <tr>
            <th scope="col" className="py-2 pr-4 font-semibold">
              Material
            </th>
            {['Quantity', 'Price', 'Value'].map((header) => (
              <th key={header} scope="col" className="py-2 pl-4 text-right font-semibold">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-steel">
          {order.items.map((item) => (
            <tr key={item.po_item_id} className="break-inside-avoid align-top">
              <td className="py-2.5 pr-4">
                {item.material_code}
                <br />
                {item.material_name}
              </td>
              <td className="py-2.5 pl-4 text-right whitespace-nowrap">
                {formatQuantity(item.quantity, item.unit)}
              </td>
              <td className="py-2.5 pl-4 text-right">
                {formatMoney(item.unit_price)} per {oneUnit(item.unit)}
              </td>
              <td className="py-2.5 pl-4 text-right whitespace-nowrap">{formatMoney(item.value)}</td>
            </tr>
          ))}
        </tbody>
        {/* A row of the body, because a table footer repeats on every printed page. */}
        <tbody className="border-t-2 border-ink">
          <tr className="font-semibold">
            <th scope="row" colSpan={3} className="py-3 pr-4 text-left">
              Total, without taxes
            </th>
            <td className="py-3 pl-4 text-right whitespace-nowrap">{formatMoney(order.total_value)}</td>
          </tr>
        </tbody>
      </table>
      <div className="mt-6 space-y-2">
        {terms && <p>Payment: {terms}</p>}
        {order.note && <p className="whitespace-pre-line">{order.note}</p>}
        <p>Please write {order.number} on the delivery note and the invoice.</p>
      </div>
    </article>
  );
}

function describeStage(order) {
  if (order.status === 'draft') return 'Draft, not sent yet';
  if (order.status === 'cancelled') return 'Cancelled';
  return formatDate(order.sent_at);
}

function Party({ title, party, children }) {
  return (
    <section>
      <h2 className="font-semibold">{title}</h2>
      <p className="mt-1">{party.name}</p>
      <p className="whitespace-pre-line">{party.address}</p>
      {[party.contact_person, party.email, party.phone].filter(Boolean).map((text) => (
        <p key={text}>{text}</p>
      ))}
      {children}
    </section>
  );
}
