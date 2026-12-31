/** The parts of a supplier's score, in the order in which they are shown. */
export const PARTS = [
  {
    name: 'delivery',
    label: 'Delivery',
    meaning: 'Orders that had arrived completely by the agreed day',
  },
  {
    name: 'quality',
    label: 'Quality',
    meaning: 'Accepted goods, out of everything that was inspected, by value',
  },
  {
    name: 'cost',
    label: 'Cost',
    meaning: 'The standard cost, out of the price paid. 100 is at or below the standard cost.',
  },
  {
    name: 'reliability',
    label: 'Reliability',
    meaning: 'What arrived at all, out of what was ordered, by value',
  },
];

/** "0.35 x 80" is what a part adds to the score. A part without data gives its weight to the others. */
export function shares(performance) {
  const known = PARTS.filter(({ name }) => performance[name] !== null);
  const used = known.reduce((sum, { name }) => sum + Number(performance.weights[name]), 0);
  return PARTS.map((part) => {
    const points = performance[part.name];
    const weight = points === null || !used ? 0 : (Number(performance.weights[part.name]) / used) * 100;
    return { ...part, points, weight, adds: (weight * Number(points)) / 100 };
  });
}
