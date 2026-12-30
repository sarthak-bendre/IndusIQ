const LAMPS = {
  good: 'bg-lamp-green',
  waiting: 'bg-lamp-amber',
  bad: 'bg-lamp-red',
  unknown: 'border-2 border-ink-soft',
};

/** A coloured lamp with its meaning in words, so colour is never the only signal. */
export default function StatusBadge({ tone, children }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <span aria-hidden="true" className={`size-3 shrink-0 rounded-full ${LAMPS[tone]}`} />
      {children}
    </span>
  );
}
