import { cleanup, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { endSession } from '../../api/client.js';
import { ADMIN, error, fakeApi, openApp, session, VIEWER } from '../../test/fakeApi.js';

const STORE = {
  user_id: 5,
  name: 'Ganesh Jadhav',
  email: 'ganesh@example.com',
  role_name: 'Store/Warehouse Executive',
  permissions: ['stock.view', 'assistant.ask'],
};
const EXAMPLES = ['Which materials are below the reorder point?', 'How many BRG-6205 do we have?'];
const INFO = { is_ready: true, model: 'llama3.2:3b', examples: EXAMPLES };
const ANSWER = {
  status: 'answered',
  topic: 'What to reorder',
  message: '12 materials are down to the reorder point.',
  filters: [{ label: 'As of', value: '31 Dec 2026' }],
  notes: [],
  figures: {
    facts: [{ label: 'To reorder', value: '12' }],
    columns: [
      { label: 'Material', is_number: false },
      { label: 'Suggested', is_number: true },
    ],
    rows: [
      ['BRG-6004', '600 pcs'],
      ['BRG-6205', '90 pcs'],
    ],
    total: 12,
    path: '/inventory/reorder',
  },
  explanation: ['BRG-6004 is down to 130 pcs.', 'BRG-6205 is 85 pcs short of the plans.'],
  is_explained: true,
  examples: [],
};
const WITHOUT = { topic: null, filters: [], notes: [], figures: null, explanation: [], is_explained: true };

function open(answer, { user = STORE, info = INFO, ...more } = {}) {
  return {
    requests: fakeApi({
      'POST /auth/refresh': session(user),
      'GET /assistant': [200, info],
      'POST /assistant/ask': answer,
      ...more,
    }),
    ...openApp('/assistant'),
  };
}

async function ask(question) {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('Your question'), question);
  await user.click(screen.getByRole('button', { name: 'Ask' }));
  return user;
}

const asked = (requests) => requests.filter(({ name }) => name === 'POST /assistant/ask').map(({ body }) => body);

afterEach(() => {
  cleanup();
  endSession();
});

test('an answer shows the figures, what they cover, and the way to the full page', async () => {
  const { requests } = open([200, ANSWER]);
  await ask('  What is low? ');

  const answer = await screen.findByRole('article', { name: 'What is low?' });
  expect(asked(requests)).toEqual([{ question: 'What is low?' }]);
  expect(answer).toHaveTextContent('12 materials are down to the reorder point.');
  expect(answer).toHaveTextContent('BRG-6004 is down to 130 pcs. BRG-6205 is 85 pcs short of the plans.');
  expect(answer).toHaveTextContent('Understood asWhat to reorder');
  expect(answer).toHaveTextContent('As of31 Dec 2026');
  const table = within(answer).getByRole('region', { name: 'What to reorder' });
  expect(within(table).getAllByRole('row').map((row) => row.textContent)).toEqual([
    'MaterialSuggested',
    'BRG-6004600 pcs',
    'BRG-620590 pcs',
  ]);
  expect(answer).toHaveTextContent('The first 2 of 12.');
  expect(within(answer).getByRole('link', { name: 'Open the full page' })).toHaveAttribute(
    'href',
    '/inventory/reorder',
  );
  expect(screen.getByLabelText('Your question')).toHaveValue('');
});

test('an example is asked with one click', async () => {
  const { requests } = open([200, ANSWER]);
  await userEvent.click(await screen.findByRole('button', { name: EXAMPLES[1] }));
  await screen.findByRole('article', { name: EXAMPLES[1] });
  expect(asked(requests)).toEqual([{ question: EXAMPLES[1] }]);
});

test('a refused question shows no figures, but what this role can ask', async () => {
  const message = 'Your role does not include this topic: purchase spending. Nothing was looked up.';
  open([200, { ...WITHOUT, status: 'not_allowed', topic: 'Purchase spending', message, examples: EXAMPLES }]);
  await ask('What did we spend?');

  const answer = await screen.findByRole('article', { name: 'What did we spend?' });
  expect(answer).toHaveTextContent(message);
  expect(within(answer).queryByRole('region')).toBeNull();
  expect(within(answer).queryByRole('link')).toBeNull();
  expect(within(answer).getAllByRole('button').map((button) => button.textContent)).toEqual(EXAMPLES);
});

test('with the AI off, the page says so and keeps the question', async () => {
  const message = "The assistant's language model is not answering, so it cannot read your question.";
  open(error(503, 'assistant_unavailable', message), { info: { ...INFO, is_ready: false } });
  expect(await screen.findByText(/The AI is not running/)).toHaveTextContent('All lists and reports still work.');
  expect(screen.queryByText(/Ollama/)).toBeNull();

  await ask('What is low?');
  expect(await screen.findByText(message)).toBeInTheDocument();
  expect(screen.queryByRole('article')).toBeNull();
  expect(screen.getByLabelText('Your question')).toHaveValue('What is low?');
});

test('an administrator reads how to start the AI', async () => {
  const user = { ...ADMIN, permissions: [...ADMIN.permissions, 'assistant.ask'] };
  open([200, ANSWER], { user, info: { ...INFO, is_ready: false } });
  expect(await screen.findByText(/Start Ollama on the server/)).toHaveTextContent('llama3.2:3b');
});

test('figures without an explanation say so, and limits are written out', async () => {
  const note = 'This covers all suppliers. It cannot be limited to one.';
  open([200, { ...ANSWER, explanation: [], is_explained: false, notes: [note] }]);
  await ask('What is low?');
  const answer = await screen.findByRole('article');
  expect(answer).toHaveTextContent('The AI stopped answering');
  expect(answer).toHaveTextContent(note);
  expect(within(answer).getByText('600 pcs')).toBeInTheDocument();
});

test('answers stay while looking at another page, newest first', async () => {
  open([200, ANSWER], { 'GET /auth/sessions': [200, []] });
  const user = await ask('First question');
  await screen.findByRole('article', { name: 'First question' });
  await ask('Second question');
  await screen.findByRole('article', { name: 'Second question' });

  await user.click(screen.getByRole('link', { name: 'System status' }));
  await user.click(screen.getByRole('link', { name: 'Assistant' }));
  const headings = (await screen.findAllByRole('article')).map(
    (article) => within(article).getByRole('heading').textContent,
  );
  expect(headings).toEqual(['Second question', 'First question']);
});

test('while it works, nothing can be asked twice', async () => {
  let finish;
  const { requests } = open(() => new Promise((resolve) => (finish = () => resolve([200, ANSWER]))));
  await ask('What is low?');
  expect(await screen.findByText(/Looking for the answer/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled();
  expect(screen.getByRole('button', { name: EXAMPLES[0] })).toBeDisabled();
  finish();
  await screen.findByRole('article');
  expect(asked(requests)).toHaveLength(1);
});

test('without the permission there is no assistant', async () => {
  open([200, ANSWER], { user: VIEWER });
  await screen.findByRole('link', { name: 'Dashboard' });
  expect(screen.queryByRole('link', { name: 'Assistant' })).toBeNull();
  expect(screen.queryByLabelText('Your question')).toBeNull();
});
