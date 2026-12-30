import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import * as api from './api.js';

export function useUsers(params) {
  return useQuery({
    queryKey: ['users', params],
    queryFn: ({ signal }) => api.fetchUsers(params, signal),
    placeholderData: keepPreviousData,
  });
}

export function useRoles() {
  return useQuery({ queryKey: ['roles'], queryFn: api.fetchRoles });
}

export function usePermissions() {
  return useQuery({ queryKey: ['permissions'], queryFn: api.fetchPermissions, staleTime: Infinity });
}

export function useAuditLog(params) {
  return useQuery({
    queryKey: ['audit-log', params],
    queryFn: ({ signal }) => api.fetchAuditLog(params, signal),
    placeholderData: keepPreviousData,
  });
}

/** Run a change, then reload the lists it affects. */
function useChange(mutationFn, ...lists) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [...lists, 'audit-log'].map((list) => queryClient.invalidateQueries({ queryKey: [list] })),
      ),
  });
}

export const useSaveUser = (userId) =>
  useChange((values) => (userId ? api.updateUser(userId, values) : api.createUser(values)), 'users');

export const useSetUserActive = () =>
  useChange(({ userId, isActive }) => api.setUserActive(userId, isActive), 'users');

export const useResetPassword = (userId) => useChange(({ password }) => api.resetPassword(userId, password));

export const useSetRolePermissions = (roleId) =>
  useChange((permissions) => api.setRolePermissions(roleId, permissions), 'roles');
