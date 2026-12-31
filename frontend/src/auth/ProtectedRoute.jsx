import { Navigate, Outlet, useLocation } from 'react-router';

import MessagePage from '../components/MessagePage.jsx';
import { useAuth } from './authContext.js';

/** Wraps routes that need a login and, if given, one of these permissions. */
export default function ProtectedRoute({ anyOf }) {
  const { user, hasSignedOut, can } = useAuth();
  const location = useLocation();

  if (user === undefined) return <p role="status">Checking your session</p>;
  if (user === null) {
    // Whoever signs in next continues an expired session, but not what someone else has finished.
    return <Navigate to="/login" replace state={hasSignedOut ? null : { from: location }} />;
  }
  if (anyOf && !can(...anyOf)) {
    return (
      <MessagePage title="Your role cannot open this page">
        You are signed in as {user.role_name}. An administrator can change what your role allows.
      </MessagePage>
    );
  }
  return <Outlet />;
}
