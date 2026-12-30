/** Labels and values: [['Email', 'a@b.co'], ...]. Leaves out rows without a value. */
export default function DetailList({ details }) {
  return (
    <dl className="divide-y divide-steel border-y border-steel">
      {details
        .filter(([, value]) => value !== null && value !== undefined)
        .map(([label, value]) => (
          <div key={label} className="grid grid-cols-[9rem_1fr] gap-4 py-3">
            <dt className="text-ink-soft">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
    </dl>
  );
}
