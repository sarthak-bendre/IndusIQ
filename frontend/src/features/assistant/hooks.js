import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { client } from '../../api/client.js';
import { useAuth } from '../../auth/authContext.js';
import { useRecord } from '../../lib/records.js';

const PATH = '/assistant';
// Longer than the API waits for the language model, which has two tasks for each question.
const LONGEST_WAIT = 130_000;
const ANSWERS_KEPT = 20;

/** Whether the AI is running, and what this role can ask. */
export const useAssistantInfo = () => useRecord(PATH);

/**
 * The answers so far, newest first. They stay while the person looks at other pages, and are gone after
 * a reload. The key holds the user, so a late answer never reaches the next person at this screen.
 */
export function useAnswers() {
  const { user } = useAuth();
  const queryKey = ['answers', user.user_id];
  const queryClient = useQueryClient();
  const { data: answers } = useQuery({
    queryKey,
    queryFn: () => [],
    initialData: [],
    staleTime: Infinity,
    gcTime: Infinity,
  });
  const ask = useMutation({
    mutationFn: (question) =>
      client.post(`${PATH}/ask`, { question }, { timeout: LONGEST_WAIT }).then(({ data }) => data),
    onSuccess: (answer, question) => {
      queryClient.setQueryData(queryKey, (before = []) =>
        [{ id: (before[0]?.id ?? 0) + 1, question, ...answer }, ...before].slice(0, ANSWERS_KEPT),
      );
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['audit-log'] });
      queryClient.invalidateQueries({ queryKey: ['records', PATH] });
    },
  });
  return { answers, ask };
}
