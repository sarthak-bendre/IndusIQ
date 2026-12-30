const BALLS = Array.from({ length: 9 }, (_, index) => {
  const angle = (index * 2 * Math.PI) / 9 - Math.PI / 2;
  return { x: 300 + 152 * Math.cos(angle), y: 300 + 152 * Math.sin(angle) };
});

/** A ball bearing marked out the way a machinist scribes it through layout blue. */
export default function ScribedBearing() {
  return (
    <svg
      viewBox="0 0 600 600"
      aria-hidden="true"
      fill="none"
      stroke="var(--color-scribe)"
      className="w-full max-w-xl"
    >
      <g strokeWidth="1" strokeDasharray="26 6 4 6" opacity="0.55">
        <path d="M300 8V592M8 300H592" />
        <circle cx="300" cy="300" r="152" />
      </g>
      <g strokeWidth="1.75">
        <circle cx="300" cy="300" r="236" />
        <circle cx="300" cy="300" r="190" />
        <circle cx="300" cy="300" r="114" />
        <circle cx="300" cy="300" r="78" />
        {BALLS.map(({ x, y }) => (
          <circle key={x} cx={x} cy={y} r="37" />
        ))}
      </g>
      <g strokeWidth="1" opacity="0.55">
        {BALLS.map(({ x, y }) => (
          <path key={x} d={`M${x - 7} ${y}h14M${x} ${y - 7}v14`} />
        ))}
      </g>
    </svg>
  );
}
