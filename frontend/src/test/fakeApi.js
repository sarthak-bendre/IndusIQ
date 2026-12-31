import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { AxiosError } from 'axios';
import { createElement } from 'react';
import { MemoryRouter } from 'react-router';

import { client } from '../api/client.js';
import App from '../App.jsx';
import AuthProvider from '../auth/AuthProvider.jsx';

export const error = (status, code, message = code, fields = {}) => [
  status,
  { error: { code, message, fields, request_id: 'test' } },
];

/**
 * Answer requests without a server. Keys look like 'GET /users'; values are
 * [status, data, headers] or a function that returns that, and headers may be left out. Returns the list of requests that were made.
 */
export function fakeApi(answers) {
  const requests = [];
  client.defaults.adapter = async (config) => {
    const name = `${config.method.toUpperCase()} ${config.url}`;
    requests.push({
      name,
      token: config.headers.Authorization,
      params: config.params,
      requestKey: config.headers['Idempotency-Key'],
      body: config.data && JSON.parse(config.data),
    });
    const answer = answers[name];
    const [status, data, headers = {}] = (typeof answer === 'function' ? await answer(config) : answer) ?? error(404, 'not_found');
    const response = { status, data, headers, config };
    if (status >= 400) throw new AxiosError('Request failed', null, config, null, response);
    return response;
  };
  return requests;
}

export const session = (user, token = 'token-1') => [200, { access_token: token, user }];

export const ADMIN = {
  user_id: 1,
  name: 'Meera Kulkarni',
  email: 'meera@example.com',
  role_name: 'Administrator',
  permissions: ['system.manage', 'audit.view'],
};
export const VIEWER = {
  user_id: 2,
  name: 'Ketan Deshpande',
  email: 'ketan@example.com',
  role_name: 'Management Viewer',
  permissions: ['spend.view'],
};

export function openApp(path) {
  return render(
    createElement(
      QueryClientProvider,
      { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
      createElement(
        MemoryRouter,
        { initialEntries: [path] },
        createElement(AuthProvider, null, createElement(App)),
      ),
    ),
  );
}
