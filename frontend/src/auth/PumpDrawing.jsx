/*
 * The pump is drawn lying on the x axis, its inlet on the left, and then turned by 30 degrees. That
 * makes it an isometric drawing: every circle around the axis is an ellipse of the same shape.
 */
const FLAT = 0.577;
const TILT = 30;
/** How far the top of a circle around the axis is from its centre, seen in such a drawing. */
const TOP = 0.8165;

const FACE = 'color-mix(in srgb, white 15%, var(--color-layout))';
const BODY = 'url(#pump-body)';
const DARK = 'var(--color-layout-deep)';

const radians = (degrees) => (degrees * Math.PI) / 180;
const range = (length) => Array.from({ length }, (_, index) => index);

/** A point on a circle around the axis. */
const around = (x, r, degrees) => [
  x + FLAT * r * Math.cos(radians(degrees)),
  r * Math.sin(radians(degrees)),
];

const ellipse = (x, r) =>
  `M${x} ${-r}A${FLAT * r} ${r} 0 0 1 ${x} ${r}A${FLAT * r} ${r} 0 0 1 ${x} ${-r}Z`;

/** What can be seen through a hole from x1 to x2. */
function opening(x1, x2, r) {
  const middle = (x1 + x2) / 2;
  const y = r * Math.sqrt(1 - ((x2 - x1) / 2 / (FLAT * r)) ** 2);
  const arc = `A${FLAT * r} ${r} 0 0 0 ${middle}`;
  return `M${middle} ${-y}${arc} ${y}${arc} ${-y}Z`;
}

const side = (x1, x2, r) =>
  `M${x1} ${-r}H${x2}A${FLAT * r} ${r} 0 0 1 ${x2} ${r}H${x1}A${FLAT * r} ${r} 0 0 1 ${x1} ${-r}Z`;

function Cylinder({ from, to, r, face = FACE }) {
  return (
    <>
      <path d={side(from, to, r)} fill={BODY} />
      <path d={ellipse(from, r)} fill={face} />
    </>
  );
}

function Ring({ from, to, r, bore }) {
  const hole = opening(from, to, bore);
  return (
    <g fillRule="evenodd">
      <path d={side(from, to, r) + hole} fill={BODY} />
      <path d={ellipse(from, bore) + hole} fill={DARK} />
      <path d={ellipse(from, r) + ellipse(from, bore)} fill={FACE} />
    </g>
  );
}

/** Round things on a face, all the same distance from the axis. */
function Circle({ x, r, size, count, start = 0, fill = DARK }) {
  return range(count).map((index) => {
    const [cx, cy] = around(x, r, start + (index * 360) / count);
    return <ellipse key={index} cx={cx} cy={cy} rx={FLAT * size} ry={size} fill={fill} />;
  });
}

/** An upright pipe with a flange, as seen without the tilt. */
function Outlet({ top, r, flange }) {
  return (
    <>
      <path d={`M${-r} ${-top}V0H${r}V${-top}`} fill={BODY} />
      <path
        d={`M${-flange} ${-top}v14A${flange} ${FLAT * flange} 0 0 0 ${flange} ${14 - top}v-14`}
        fill={BODY}
      />
      <ellipse cy={-top} rx={flange} ry={FLAT * flange} fill={FACE} />
      <ellipse cy={-top} rx={r - 8} ry={FLAT * (r - 8)} fill={DARK} />
      {range(6).map((index) => {
        const angle = radians(30 + index * 60);
        const distance = (flange + r) / 2;
        return (
          <ellipse
            key={index}
            cx={distance * Math.cos(angle)}
            cy={FLAT * distance * Math.sin(angle) - top}
            rx="4.5"
            ry={FLAT * 4.5}
            fill={DARK}
          />
        );
      })}
    </>
  );
}

/** A block standing on the floor, as seen without the tilt: length runs along the axis. */
function Block({ length, width, height, y }) {
  const [dx, dy] = [Math.cos(radians(TILT)), Math.sin(radians(TILT))];
  const point = (along, across, up) => `${dx * (along + across)} ${y + dy * (across - along) - up}`;
  const [l, w] = [length / 2, width / 2];
  const face = (...points) => `M${points.join('L')}Z`;
  return (
    <>
      <path
        d={face(point(-l, -w, 0), point(-l, w, 0), point(-l, w, height), point(-l, -w, height))}
        fill={FACE}
      />
      <path
        d={face(point(-l, w, 0), point(l, w, 0), point(l, w, height), point(-l, w, height))}
        fill={DARK}
      />
      <path
        d={face(point(-l, -w, height), point(-l, w, height), point(l, w, height), point(l, -w, height))}
        fill={BODY}
      />
    </>
  );
}

const upright = (x) => `translate(${x} 0) rotate(${TILT})`;

function Motor() {
  return (
    <>
      <g transform={upright(190)}>
        <Block length={170} width={210} height={20} y={128} />
      </g>
      <Cylinder from={280} to={326} r={112} />
      <Cylinder from={72} to={290} r={122} />
      {range(17).map((index) => {
        const [x, y] = around(0, 122, index * 10 - 80);
        return <path key={index} d={`M${96 + x} ${y}H${274 + x}`} opacity="0.7" />;
      })}
      <g transform={upright(180)}>
        <Block length={92} width={70} height={42} y={-TOP * 116} />
      </g>
      <Cylinder from={50} to={72} r={138} />
      <Circle x={50} r={120} size={7} count={8} start={22} />
      <path d={ellipse(50, 92)} fill={BODY} />
      <path d={ellipse(50, 60)} fill={DARK} />
    </>
  );
}

function Shaft() {
  return (
    <>
      <Cylinder from={30} to={118} r={25} />
      <Cylinder from={-62} to={30} r={18} />
      <path d={`M${around(-40, 18, -28).join(' ')}h36`} strokeWidth="5" stroke={DARK} strokeLinecap="round" />
    </>
  );
}

function Bearing() {
  return (
    <>
      <Ring from={26} to={52} r={64} bore={25} />
      <path d={ellipse(26, 51) + ellipse(26, 37)} fill={DARK} fillRule="evenodd" />
      <Circle x={26} r={44} size={9} count={9} fill={FACE} />
    </>
  );
}

function Seal() {
  return (
    <>
      <Ring from={12} to={26} r={42} bore={19} />
      <Ring from={-2} to={12} r={31} bore={19} />
    </>
  );
}

/** One blade of the impeller, curved against the direction it turns in. */
function blade(x, start) {
  const curve = (from, turn) =>
    range(11).map((step) => around(x, 32 + 7 * step, start + from + turn * (step / 10) ** 0.8).join(' '));
  return `M${[...curve(0, 78), ...curve(13, 72).reverse()].join('L')}Z`;
}

function Impeller() {
  return (
    <>
      <Cylinder from={-14} to={0} r={116} />
      {range(6).map((index) => (
        <g key={index}>
          <path d={blade(-14, index * 60)} fill={DARK} />
          <path d={blade(-26, index * 60)} fill={BODY} />
        </g>
      ))}
      <Cylinder from={-34} to={-14} r={32} />
      <path d={ellipse(-34, 18)} fill={DARK} />
    </>
  );
}

function Casing() {
  return (
    <>
      <Cylinder from={24} to={46} r={156} />
      <g transform={upright(-16)}>
        <Outlet top={212} r={46} flange={70} />
      </g>
      <Cylinder from={-56} to={24} r={146} />
      <path d={ellipse(-56, 118)} fill={BODY} />
      <Cylinder from={-112} to={-56} r={64} />
      <Cylinder from={-128} to={-112} r={92} />
      <Circle x={-128} r={77} size={6.5} count={8} start={22} />
      <path d={ellipse(-128, 54)} fill={BODY} />
      <path d={opening(-128, -92, 54)} fill={DARK} />
    </>
  );
}

/** From back to front, so that each part covers what is behind it. `away` is its place when apart. */
const PARTS = [
  { name: 'Motor', Shape: Motor, away: 345, middle: 100, label: 176 },
  { name: 'Shaft', Shape: Shaft, away: 190, middle: 40, label: 76 },
  { name: 'Bearing', Shape: Bearing, away: -5, middle: 39, label: 92 },
  { name: 'Seal', Shape: Seal, away: -100, middle: 12, label: 76 },
  { name: 'Impeller', Shape: Impeller, away: -215, middle: -8, label: 130 },
  { name: 'Casing', Shape: Casing, away: -455, middle: 0, label: 168 },
];

/** A name below a part, with a line that leads to it. A lamp makes the name the state of that part. */
function Label({ y, lamp, children }) {
  return (
    <g stroke="none" fontSize="20" fontWeight="500">
      <path d={`M0 ${y}v34`} stroke="var(--color-scribe)" />
      {lamp && <circle key={lamp} cx="-62" cy={y + 51} r="8" fill={lamp} className="animate-lamp-change" />}
      <text x={lamp ? -46 : 0} y={y + 58} textAnchor={lamp ? 'start' : 'middle'} fill="white">
        {children}
      </text>
    </g>
  );
}

/**
 * What IndusIQ is for, told with one pump: a bearing is short, it gets ordered, and with the last part
 * in place the pump can be built.
 */
export default function PumpDrawing({ isOrdered, isBuilt, className }) {
  return (
    <svg
      viewBox="0 0 1440 900"
      aria-hidden="true"
      fill="none"
      stroke="var(--color-scribe)"
      strokeWidth="1.5"
      strokeLinejoin="round"
      className={className}
    >
      <linearGradient id="pump-body" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="color-mix(in srgb, white 24%, var(--color-layout))" />
        <stop offset="1" stopColor="var(--color-layout-deep)" />
      </linearGradient>
      <g className="pump-whole" data-built={isBuilt}>
        <g transform={`translate(560 445) rotate(${-TILT}) scale(0.86)`}>
          <path
            d="M-680 0H790"
            strokeDasharray="26 6 4 6"
            strokeWidth="1"
            className={`pump-fade ${isBuilt ? 'opacity-0' : 'opacity-50'}`}
          />
          {PARTS.map(({ name, Shape, away, middle, label }, index) => {
            const isMissing = name === 'Bearing' && !isBuilt;
            return (
              <g
                key={name}
                className="pump-part"
                style={{
                  '--place': isBuilt ? 'none' : `translateX(${away}px)`,
                  // Built from the motor forward, each part on the one before it.
                  '--wait': isBuilt ? `${index * 90}ms` : undefined,
                }}
              >
                <g {...(isMissing && { strokeDasharray: '6 4', fillOpacity: 0.2 })}>
                  <Shape />
                </g>
                <g
                  transform={upright(middle)}
                  className={`pump-fade max-lg:hidden ${isBuilt ? 'opacity-0' : ''}`}
                >
                  {isMissing ? (
                    <Label y={label} lamp={isOrdered ? 'var(--color-lamp-amber)' : 'var(--color-lamp-red)'}>
                      {isOrdered ? 'Bearing ordered' : 'Bearing short'}
                    </Label>
                  ) : (
                    <Label y={label}>{name}</Label>
                  )}
                </g>
              </g>
            );
          })}
          {isBuilt && (
            <g transform={upright(60)} className="pump-fade max-lg:hidden">
              <Label y={190} lamp="var(--color-lamp-green)">
                Ready to build
              </Label>
            </g>
          )}
        </g>
      </g>
    </svg>
  );
}
