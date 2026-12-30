import { Navigate, Outlet, useLocation } from 'react-router';

import MessagePage from '../components/MessagePage.jsx';
import { useAuth } from './authContext.js';

/** Wraps routes that need a login and, if given, one of these permissions. */
export default function ProtectedRoute({ anyOf }) {
  const { user, can } = useAuth();
  const location = useLocation();

  if (user === undefined) return <p role="status">Checking your session</p>;
  if (user === null) return <Navigate to="/login" replace state={{ from: location }} />;
  if (anyOf && !can(...anyOf)) {
    return (
      <MessagePage title="Your role cannot open this page">
        You are signed in as {user.role_name}. An administrator can change what your role allows.
      </MessagePage>
    );
  }
  return <Outlet />;
}
