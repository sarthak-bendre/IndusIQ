import { useQuery } from '@tanstack/react-query';

import { fetchHealth } from './api.js';

export const CHECK_EVERY_SECONDS = 5;

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: CHECK_EVERY_SECONDS * 1000,
    // Show a failure at once; the next check is only seconds away.
    retry: false,
  });
}

/** Turn the query into one state: checking, up, database-down or api-down. */
export function readHealth({ data, isPending, isError }) {
  if (isPending) return 'checking';
  // After a failure `data` still holds the last good answer, so look at the error first.
  if (isError) return 'api-down';
  return data.database.status === 'up' ? 'up' : 'database-down';
}
