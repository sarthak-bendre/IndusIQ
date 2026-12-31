import { useState } from 'react';

import { useAuth } from '../../auth/authContext.js';
import Button from '../../components/Button.jsx';
import ErrorMessage from '../../components/ErrorMessage.jsx';
import FormField from '../../components/FormField.jsx';
import Answer from './Answer.jsx';
import Examples from './Examples.jsx';
import { useAnswers, useAssistantInfo } from './hooks.js';

export default function AssistantPage() {
  const { can } = useAuth();
  const { data: info } = useAssistantInfo();
  const { answers, ask } = useAnswers();
  const [text, setText] = useState('');

  function send(question) {
    if (!question.trim() || ask.isPending) return;
    // It stays in the box until there is an answer, so that nobody has to type it twice.
    setText(question);
    ask.mutate(question.trim(), { onSuccess: () => setText('') });
  }

  return (
    <>
      <h1 className="wide-heading text-3xl md:text-4xl">Assistant</h1>
      <p className="mt-3 mb-8 max-w-prose text-ink-soft">
        Ask about stock, purchasing and suppliers in your own words. The AI only reads your question and
        picks what to show. Every figure and sentence comes from IndusIQ.
      </p>

      {info?.is_ready === false && (
        <p className="mb-6 max-w-prose border-l-4 border-ink-soft bg-white px-4 py-3">
          The AI is not running, so it cannot read questions at the moment. All lists and reports still
          work.
          {can('system.manage') && ` Start Ollama on the server, and check that it has ${info.model}.`}
        </p>
      )}

      <form
        className="flex max-w-3xl flex-col gap-3 sm:flex-row sm:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          send(text);
        }}
      >
        <div className="flex-1">
          <FormField
            label="Your question"
            value={text}
            maxLength={300}
            autoComplete="off"
            onChange={({ target }) => setText(target.value)}
          />
        </div>
        <Button type="submit" className="h-11" disabled={ask.isPending || !text.trim()}>
          Ask
        </Button>
      </form>

      <div className="mt-4 max-w-prose">
        <p role="status" className="text-ink-soft">
          {ask.isPending &&
            'Looking for the answer. The first question can take 15 seconds, because the AI has to start.'}
          {ask.isSuccess && <span className="sr-only">{answers[0]?.message}</span>}
        </p>
        <ErrorMessage>{ask.isError && ask.error.message}</ErrorMessage>
      </div>

      {answers.length === 0 && info && (
        <section aria-label="Examples" className="mt-8">
          <h2 className="mb-3 text-xl font-semibold">What you can ask</h2>
          <Examples questions={info.examples} onAsk={send} isDisabled={ask.isPending} />
        </section>
      )}

      <div className="mt-10 space-y-14">
        {answers.map((answer) => (
          <Answer key={answer.id} answer={answer} onAsk={send} isDisabled={ask.isPending} />
        ))}
      </div>
    </>
  );
}
