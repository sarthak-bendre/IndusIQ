import { useAuth } from './authContext.js';

/** Show children only with this permission. This is a convenience: the API makes the real decision. */
export default function Can({ permission, children }) {
  return useAuth().can(permission) ? children : null;
}
