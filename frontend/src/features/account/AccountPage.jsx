import { useAuth } from '../../auth/authContext.js';

export default function AccountPage() {
  const { user } = useAuth();
  const details = [
    ['Email', user.email],
    ['Role', user.role_name],
  ];

  return (
    <div className="max-w-prose">
      <h1 className="wide-heading text-3xl md:text-4xl">{user.name}</h1>
      <dl className="mt-7 divide-y divide-steel border-y border-steel">
        {details.map(([label, value]) => (
          <div key={label} className="grid grid-cols-[6rem_1fr] gap-4 py-3">
            <dt className="text-ink-soft">{label}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-5 text-ink-soft">
        The menu shows what your role can open. An administrator can change your details, role or
        password.
      </p>
    </div>
  );
}
