import { useMutation, useQueryClient } from '@tanstack/react-query';

/** Run a change, then reload the data it affects. Every change also adds to the audit log. */
export function useChange(mutationFn, ...affected) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () =>
      Promise.all(
        [...affected, 'audit-log'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
      ),
  });
}
