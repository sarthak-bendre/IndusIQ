import { client } from '../../api/client.js';

const read = (response) => response.data;

export const fetchUsers = (params, signal) => client.get('/users', { params, signal }).then(read);
export const createUser = (user) => client.post('/users', user).then(read);
export const updateUser = (userId, changes) => client.patch(`/users/${userId}`, changes).then(read);
export const setUserActive = (userId, isActive) =>
  client.post(`/users/${userId}/${isActive ? 'activate' : 'deactivate'}`).then(read);
export const resetPassword = (userId, password) => client.post(`/users/${userId}/password`, { password });

export const fetchRoles = () => client.get('/roles').then(read);
export const fetchPermissions = () => client.get('/permissions').then(read);
export const setRolePermissions = (roleId, permissions) =>
  client.put(`/roles/${roleId}/permissions`, { permissions }).then(read);

export const fetchAuditLog = (params, signal) => client.get('/audit-logs', { params, signal }).then(read);
