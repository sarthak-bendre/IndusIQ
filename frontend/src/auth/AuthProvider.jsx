import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { client, endSession, onUserChange, refreshSession, startSession } from '../api/client.js';
import { AuthContext } from './authContext.js';

const SIGNED_OUT = 'signed-out';

export default function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);
  const userId = useRef(null);
  const otherTabs = useRef(null);
  const queryClient = useQueryClient();

  const changeUser = useCallback(
    (next) => {
      // Someone else may sign in next, so do not leave this person's data in memory.
      if (userId.current !== null && next?.user_id !== userId.current) queryClient.clear();
      userId.current = next?.user_id ?? null;
      setUser(next);
    },
    [queryClient],
  );

  useEffect(() => {
    onUserChange(changeUser);
    // The refresh cookie may still hold a session from before the page was reloaded.
    refreshSession().catch(() => changeUser(null));

    otherTabs.current = new BroadcastChannel('indusiq-session');
    otherTabs.current.onmessage = ({ data }) => data === SIGNED_OUT && endSession();
    return () => otherTabs.current.close();
  }, [changeUser]);

  const value = useMemo(
    () => ({
      user,
      can: (...permissions) => permissions.some((code) => user?.permissions.includes(code)),
      async logIn(credentials) {
        const { data } = await client.post('/auth/login', credentials, { isAuthCall: true });
        startSession(data);
      },
      async logOut() {
        // If this fails the cookie still works, so stay signed in and let the caller say so.
        await client.post('/auth/logout', null, { isAuthCall: true });
        endSession();
        otherTabs.current.postMessage(SIGNED_OUT);
      },
      async reloadUser() {
        const { data } = await client.get('/auth/me');
        changeUser(data);
      },
    }),
    [user, changeUser],
  );

  return <AuthContext value={value}>{children}</AuthContext>;
}
