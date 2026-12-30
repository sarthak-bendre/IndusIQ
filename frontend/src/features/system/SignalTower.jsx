const LAMPS = [
  { name: 'red', y: 22, lit: 'var(--color-lamp-red)', off: '#6d4a55' },
  { name: 'amber', y: 84, lit: 'var(--color-lamp-amber)', off: '#75684f' },
  { name: 'green', y: 146, lit: 'var(--color-lamp-green)', off: '#456662' },
];

/** The signal tower that stands on a production line. The heading beside it says the same in words. */
export default function SignalTower({ lit }) {
  const litLamp = LAMPS.find((lamp) => lamp.name === lit);

  return (
    <svg viewBox="0 0 120 330" aria-hidden="true" className="h-44 w-auto shrink-0 self-start md:h-88">
      {/* Drawn first, so the glow stays behind the tower and does not tint the other lamps. */}
      <ellipse cx="60" cy={litLamp.y + 29} rx="60" ry="50" fill={litLamp.lit} opacity="0.2" />
      <rect x="30" y="10" width="60" height="12" rx="5" fill="var(--color-ink)" />
      {LAMPS.map((lamp) => {
        const isLit = lamp.name === lit;
        return (
          <g key={lamp.name}>
            <rect x="28" y={lamp.y} width="64" height="58" fill={lamp.off} />
            {isLit && (
              <g className="animate-lamp-change">
                <rect x="28" y={lamp.y} width="64" height="58" fill={lamp.lit} />
                <rect x="37" y={lamp.y} width="9" height="58" fill="white" opacity="0.45" />
              </g>
            )}
            <rect x="28" y={lamp.y + 58} width="64" height="4" fill="var(--color-ink)" />
          </g>
        );
      })}
      <rect x="34" y="208" width="52" height="14" fill="var(--color-ink)" />
      <rect x="54" y="222" width="12" height="88" fill="#8b95a3" />
      <rect x="26" y="308" width="68" height="12" rx="2" fill="var(--color-ink)" />
    </svg>
  );
}
