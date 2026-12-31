import { NavLink } from 'react-router';

function tabClass({ isActive }) {
  const state = isActive ? 'border-layout font-semibold' : 'border-transparent text-ink-soft hover:text-ink';
  return `block border-b-3 py-2 ${state}`;
}

/**
 * Links between the pages of one section. tabs: [{ to, label, end }]. With end: false, the tab is also
 * marked on the pages below it.
 */
export default function Tabs({ label, tabs }) {
  // One tab leads nowhere else.
  if (tabs.length < 2) return null;
  return (
    <nav aria-label={label} className="mb-8 border-b border-steel">
      <ul className="-mb-px flex gap-7">
        {tabs.map(({ to, label: text, end = true }) => (
          <li key={text}>
            <NavLink to={to} end={end} className={tabClass}>
              {text}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
