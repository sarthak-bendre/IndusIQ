import { NavLink } from 'react-router';

function tabClass({ isActive }) {
  const state = isActive ? 'border-layout font-semibold' : 'border-transparent text-ink-soft hover:text-ink';
  return `block border-b-3 py-2 ${state}`;
}

/** Links between the pages of one section. tabs: [{ to, label }] */
export default function Tabs({ label, tabs }) {
  return (
    <nav aria-label={label} className="mb-8 border-b border-steel">
      <ul className="-mb-px flex gap-7">
        {tabs.map(({ to, label: text }) => (
          <li key={to}>
            <NavLink to={to} end className={tabClass}>
              {text}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
