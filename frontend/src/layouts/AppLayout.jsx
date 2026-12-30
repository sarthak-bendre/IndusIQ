import { NavLink, Outlet } from 'react-router';

const LINKS = [{ to: '/status', label: 'System status' }];

function linkClass({ isActive }) {
  const state = isActive
    ? 'border-white bg-layout-deep font-semibold text-white'
    : 'border-transparent text-scribe hover:text-white';
  return `block border-b-2 px-4 py-2.5 focus-visible:outline-white md:border-b-0 md:border-l-2 md:px-6 ${state}`;
}

export default function AppLayout() {
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[15rem_1fr]">
      <header className="flex items-center justify-between bg-layout text-white md:block">
        <p className="wide-heading px-4 py-3 text-xl md:px-6 md:pt-7 md:pb-8 md:text-2xl">IndusIQ</p>
        <nav aria-label="Main">
          <ul className="flex md:block">
            {LINKS.map(({ to, label }) => (
              <li key={to}>
                <NavLink to={to} className={linkClass}>
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main className="px-4 py-8 md:px-12 md:py-14">
        <Outlet />
      </main>
    </div>
  );
}
