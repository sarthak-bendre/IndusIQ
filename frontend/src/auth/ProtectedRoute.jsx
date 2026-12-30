import { Navigate, Outlet, useLocation } from 'react-router';

import MessagePage from '../components/MessagePage.jsx';
import { useAuth } from './authContext.js';

/** Wraps routes that need a login and, if given, a permission. */
export default function ProtectedRoute({ permission }) {
  const { user, can } = useAuth();
  const location = useLocation();

  if (user === undefined) return <p role="status">Checking your session</p>;
  if (user === null) return <Navigate to="/login" replace state={{ from: location }} />;
  if (permission && !can(permission)) {
    return (
      <MessagePage title="Your role cannot open this page">
        You are signed in as {user.role_name}. An administrator can change what your role allows.
      </MessagePage>
    );
  }
  return <Outlet />;
}
