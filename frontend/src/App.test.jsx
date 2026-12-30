import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';

import App from './App.jsx';
import { fetchHealth } from './features/system/api.js';

vi.mock('./features/system/api.js');

const UP = { status: 'ok', database: { status: 'up', response_ms: 2.4 } };
const DATABASE_DOWN = { status: 'degraded', database: { status: 'down', response_ms: null } };

function openApp(path = '/') {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

// The page checks every 5 seconds; the extra moment lets the answer reach the screen.
const nextCheck = () => act(() => vi.advanceTimersByTimeAsync(5100));
const heading = () => screen.getByRole('heading', { level: 1 }).textContent;

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.resetAllMocks();
});

test('shows that it is checking until the first answer', () => {
  fetchHealth.mockReturnValue(new Promise(() => {}));
  openApp();
  expect(heading()).toBe('Checking the system');
});

test('turns red when Oracle stops and green when it returns', async () => {
  fetchHealth.mockResolvedValue(UP);
  openApp();
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(heading()).toBe('Everything is running');
  expect(screen.getByText('Answering in 2.4 ms')).toBeInTheDocument();

  fetchHealth.mockResolvedValue(DATABASE_DOWN);
  await nextCheck();
  expect(heading()).toBe('The database is not answering');
  expect(screen.getByText('Not answering')).toBeInTheDocument();

  fetchHealth.mockResolvedValue(UP);
  await nextCheck();
  expect(heading()).toBe('Everything is running');
});

test('does not keep showing the last good answer when the API stops', async () => {
  fetchHealth.mockResolvedValue(UP);
  openApp();
  await act(() => vi.advanceTimersByTimeAsync(0));

  fetchHealth.mockRejectedValue(new Error('no answer'));
  await nextCheck();
  expect(heading()).toBe('The API is not answering');
  expect(screen.getByText('Unknown until the API answers')).toBeInTheDocument();
});

test('says so when an address does not exist', () => {
  fetchHealth.mockResolvedValue(UP);
  openApp('/nothing-here');
  expect(heading()).toBe('There is no page at this address');
});
