import FormField from '../../components/FormField.jsx';
import { today } from '../../lib/format.js';
import { usualPeriods } from '../../lib/usePeriod.js';

/** The dates of a report. error: what the API said about them. */
export default function PeriodFilter({ period, onChange, error }) {
  const periods = usualPeriods();
  const chosen = periods.findIndex(({ from, to }) => from === period.from && to === period.to);
  const options = periods.map(({ label }, index) => ({ value: String(index), label }));
  const message = (name) => error?.fields?.[name] && { message: error.fields[name] };

  return (
    <div className="my-6 grid max-w-2xl gap-4 sm:grid-cols-3">
      <FormField
        label="Period"
        value={chosen < 0 ? 'own' : String(chosen)}
        options={chosen < 0 ? [...options, { value: 'own', label: 'Own dates' }] : options}
        onChange={({ target }) => {
          const { from, to } = periods[target.value];
          onChange({ from, to });
        }}
      />
      <FormField
        label="From"
        type="date"
        max={period.to}
        value={period.from}
        error={message('from')}
        onChange={({ target }) => onChange({ ...period, from: target.value })}
      />
      <FormField
        label="To"
        type="date"
        min={period.from}
        max={today()}
        value={period.to}
        error={message('to')}
        onChange={({ target }) => onChange({ ...period, to: target.value })}
      />
    </div>
  );
}
