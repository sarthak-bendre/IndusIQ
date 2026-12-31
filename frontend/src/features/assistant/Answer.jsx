import { useId } from 'react';
import { Link } from 'react-router';

import DetailList from '../../components/DetailList.jsx';
import Table from '../../components/Table.jsx';
import Examples from './Examples.jsx';

const asDetail = ({ label, value }) => [label, value];

/** One question, what IndusIQ found, and exactly which records and days that covers. */
export default function Answer({ answer, onAsk, isDisabled }) {
  const headingId = useId();
  const { question, topic, message, explanation, filters, notes, figures, examples } = answer;

  return (
    <article aria-labelledby={headingId} className="border-t-2 border-ink pt-5">
      <h2 id={headingId} className="wide-heading text-xl break-words md:text-2xl">
        {question}
      </h2>
      <div className="mt-3 max-w-prose space-y-3">
        <p className="text-lg font-semibold">{message}</p>
        {explanation.length > 0 && <p>{explanation.join(' ')}</p>}
        {!answer.is_explained && (
          <p className="text-ink-soft">
            The AI stopped answering, so there are no further details. The figures are complete.
          </p>
        )}
        {notes.map((note) => (
          <p key={note} className="border-l-4 border-ink-soft bg-white px-4 py-3">
            {note}
          </p>
        ))}
      </div>

      {figures && (
        <div className="mt-6 space-y-6">
          <div className="grid max-w-4xl items-start gap-x-10 gap-y-6 lg:grid-cols-2">
            <DetailList details={[['Understood as', topic], ...filters.map(asDetail)]} />
            <DetailList details={figures.facts.map(asDetail)} />
          </div>
          {figures.rows.length > 0 && <Figures figures={figures} label={topic} />}
          <p>
            <Link to={figures.path} className="text-link">
              Open the full page
            </Link>
          </p>
        </div>
      )}

      {examples.length > 0 && (
        <div className="mt-6">
          <p className="mb-3">You can ask, for example:</p>
          <Examples questions={examples} onAsk={onAsk} isDisabled={isDisabled} />
        </div>
      )}
    </article>
  );
}

function Figures({ figures: { columns, rows, total }, label }) {
  return (
    <div>
      <Table
        label={label}
        columns={columns.map(({ label: header, is_number: isNumber }, index) => ({
          header,
          isNumber,
          // Wide enough on a phone to keep a code such as BRG-6205 on one line.
          className: isNumber ? '' : 'min-w-36',
          render: ({ cells }) => cells[index],
        }))}
        rows={rows.map((cells, position) => ({ cells, position }))}
        rowKey={({ position }) => position}
      />
      {total > rows.length && (
        <p className="mt-3 text-ink-soft">
          The first {rows.length} of {total}.
        </p>
      )}
    </div>
  );
}
