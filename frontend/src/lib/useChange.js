import { useMutation, useQueryClient } from '@tanstack/react-query';

/**
 * Run a change, then reload the data it affects. Every change also adds to the audit log. A refused
 * change reloads as well, because it often means that this page is out of date.
 */
export function useChange(mutationFn, ...affected) {
  const queryClient = useQueryClient();
  const reload = () =>
    Promise.all(
      [...affected, 'audit-log'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
    );
  return useMutation({
    mutationFn,
    onSuccess: reload,
    // Not returned, so the error shows at once instead of after the reload.
    onError: () => {
      reload();
    },
  });
}
