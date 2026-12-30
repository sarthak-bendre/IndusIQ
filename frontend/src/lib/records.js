import { keepPreviousData, useQuery } from '@tanstack/react-query';

import { client } from '../api/client.js';
import { useChange } from './useChange.js';

/*
 * Materials, warehouses, suppliers and supplier materials all work the same way: a path such as
 * "/materials" lists and adds records, "/materials/3" is one record, and "/materials/3/activate"
 * and "/deactivate" change its status. They and the stock refer to each other, so a change to any
 * of them reloads them all.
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

export const useRecord = (path) => useGet(path);

export const useAdd = (path) => useChange((values) => client.post(path, values), KEY);

export const useEdit = (path) => useChange((changes) => client.patch(path, changes), KEY);

export const useSetActive = (path) =>
  useChange((isActive) => client.post(`${path}/${isActive ? 'activate' : 'deactivate'}`), KEY);

/** The request key makes a repeat harmless: a second click, or a retry after a lost connection. */
export const useStockAction = (action, requestKey) =>
  useChange(
    (values) =>
      client.post(`/inventory/${action}`, values, { headers: { 'Idempotency-Key': requestKey } }),
    KEY,
  );
