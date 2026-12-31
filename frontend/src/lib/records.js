import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { client } from '../api/client.js';
import { useChange } from './useChange.js';

/*
 * Everything people record works the same way: a path such as "/materials" lists and adds records,
 * "/materials/3" is one record, and "/materials/3/activate" is an action on it. Records refer to each
 * other, so a change to any of them reloads them all.
 */
const KEY = 'records';

function useGet(path, params, options) {
  return useQuery({
    queryKey: [KEY, path, params],
    queryFn: ({ signal }) => client.get(path, { params, signal }).then(({ data }) => data),
    ...options,
  });
}

export const useList = (path, params, options) =>
  useGet(path, params, { placeholderData: keepPreviousData, ...options });

export const useRecord = (path, options) => useGet(path, undefined, options);

/** Run a change to any record, then reload them all. */
export const useRecordChange = (mutationFn) => useChange(mutationFn, KEY);

/** Adds a record, or runs an action such as "/procurement/requisitions/3/submit". */
export const useAdd = (path) => useChange((values) => client.post(path, values), KEY);

export const useEdit = (path) => useChange((changes) => client.patch(path, changes), KEY);

export const useReplace = (path) => useChange((values) => client.put(path, values), KEY);

export const useRemove = (path) => useChange(() => client.delete(path), KEY);

export const useSetActive = (path) =>
  useChange((isActive) => client.post(`${path}/${isActive ? 'activate' : 'deactivate'}`), KEY);

/** crypto.randomUUID would be shorter, but browsers offer it only over HTTPS. */
function newRequestKey() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), (part) => part.toString(16)).join('-');
}

/**
 * An action that changes stock. It keeps one request key for as long as its form is open, which makes
 * a repeat harmless: a second click, or a retry after a lost connection.
 */
export function useStockAction(path) {
  const [requestKey] = useState(newRequestKey);
  return useChange(
    (values) => client.post(path, values, { headers: { 'Idempotency-Key': requestKey } }),
    KEY,
  );
}
