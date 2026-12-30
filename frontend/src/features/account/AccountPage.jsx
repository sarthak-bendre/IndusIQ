import { useAuth } from '../../auth/authContext.js';
import DetailList from '../../components/DetailList.jsx';

export default function AccountPage() {
  const { user } = useAuth();

  return (
    <div className="max-w-prose space-y-6">
      <h1 className="wide-heading text-3xl md:text-4xl">{user.name}</h1>
      <DetailList
        details={[
          ['Email', user.email],
          ['Role', user.role_name],
        ]}
      />
      <p className="text-ink-soft">
        The menu shows what your role can open. An administrator can change your details, role or
        password.
      </p>
    </div>
  );
}
