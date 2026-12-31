import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';

import { client } from '../../api/client.js';
import { useAuth } from '../../auth/authContext.js';
import { useRecord } from '../../lib/records.js';
import { CAN_GET_ALERTS } from './access.js';

const COUNT = '/alerts/count';
const ASK_EVERY = 2 * 60_000;

/** How many alerts this person has not seen yet, for the menu. 0 for roles that get none. */
export function useNewAlerts() {
  const { user, can } = useAuth();
  const { data } = useRecord(COUNT, {
    enabled: Boolean(user) && can(...CAN_GET_ALERTS),
    refetchInterval: ASK_EVERY,
  });
  return data?.new ?? 0;
}

/**
 * Tells the API that everything up to this alert was on the page. Only the number in the menu reloads:
 * the list keeps its marks, so that people can still tell what was new to them.
 */
export function useMarkSeen(alertId) {
  const queryClient = useQueryClient();
  const { mutate } = useMutation({
    mutationFn: (id) => client.post('/alerts/seen', { alert_id: id }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['records', COUNT] }),
  });
  useEffect(() => {
    if (alertId) mutate(alertId);
  }, [alertId, mutate]);
}
