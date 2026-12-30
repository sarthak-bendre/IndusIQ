import { createContext, use } from 'react';

export const AuthContext = createContext(null);

/** { user, can, logIn, logOut, reloadUser }. user is undefined while checking, null if signed out. */
export function useAuth() {
  return use(AuthContext);
}
