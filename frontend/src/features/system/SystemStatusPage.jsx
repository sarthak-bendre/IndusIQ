import StatusBadge from '../../components/StatusBadge.jsx';
import { formatTime } from '../../lib/format.js';
import { CHECK_EVERY_SECONDS, readHealth, useHealth } from './hooks.js';
import SignalTower from './SignalTower.jsx';

const CHECKING = { tone: 'waiting', text: 'Checking' };
const ANSWERING = { tone: 'good', text: 'Answering' };
const NOT_ANSWERING = { tone: 'bad', text: 'Not answering' };
const UNKNOWN = { tone: 'unknown', text: 'Unknown until the API answers' };

const VIEWS = {
  checking: {
    lamp: 'amber',
    title: 'Checking the system',
    message: 'Waiting for the first answer from the API.',
    api: CHECKING,
    database: CHECKING,
  },
  up: {
    lamp: 'green',
    title: 'Everything is running',
    message: 'The API and the Oracle database are both answering.',
    api: ANSWERING,
    database: ANSWERING,
  },
  'database-down': {
    lamp: 'red',
    title: 'The database is not answering',
    message: 'Nothing can be loaded or saved until Oracle is back.',
    api: ANSWERING,
    database: NOT_ANSWERING,
  },
  'api-down': {
    lamp: 'red',
    title: 'The API is not answering',
    message: 'Nothing can be loaded or saved until it is back.',
    api: NOT_ANSWERING,
    database: UNKNOWN,
  },
};

// Start-up commands help on a development PC only, so the built app does not contain them.
const START_COMMANDS = import.meta.env.DEV
  ? {
      'database-down': { where: 'the project folder', command: 'docker compose up -d --wait oracle' },
      'api-down': {
        where: 'the backend folder',
        command:
          '.venv\\Scripts\\python -m uvicorn app.main:create_app --factory --reload --reload-dir app',
      },
    }
  : {};

function Row({ label, children }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-4 py-3 sm:grid-cols-[10rem_1fr]">
      <dt className="text-ink-soft">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

export default function SystemStatusPage() {
  const health = useHealth();
  const state = readHealth(health);
  const view = VIEWS[state];
  const start = START_COMMANDS[state];
  const lastChecked = Math.max(health.dataUpdatedAt, health.errorUpdatedAt);

  return (
    <div className="flex max-w-4xl flex-col gap-8 md:flex-row md:gap-16">
      <SignalTower lit={view.lamp} />
      <div className="min-w-0 flex-1 md:pt-3">
        <div role="status">
          <h1 className="wide-heading text-3xl leading-tight md:text-[2.75rem]">{view.title}</h1>
          <p className="mt-3 max-w-prose text-lg text-ink-soft">{view.message}</p>
        </div>

        {start && (
          <div className="mt-5 max-w-prose">
            <p>To start it on this PC, run this in {start.where}:</p>
            <code className="mt-2 block rounded-sm bg-ink px-4 py-3 text-sm break-words text-white">
              {start.command}
            </code>
          </div>
        )}

        <dl className="mt-9 max-w-prose divide-y divide-steel border-y border-steel">
          <Row label="API">
            <StatusBadge tone={view.api.tone}>{view.api.text}</StatusBadge>
          </Row>
          <Row label="Oracle database">
            <StatusBadge tone={view.database.tone}>
              {view.database.text}
              {state === 'up' && ` in ${health.data.database.response_ms} ms`}
            </StatusBadge>
          </Row>
          <Row label="Last checked">{lastChecked > 0 ? formatTime(lastChecked) : 'Not yet'}</Row>
        </dl>
        <p className="mt-3 text-sm text-ink-soft">
          Checks again every {CHECK_EVERY_SECONDS} seconds while this page is open.
        </p>
      </div>
    </div>
  );
}
