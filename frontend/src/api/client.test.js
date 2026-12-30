import { AxiosError, CanceledError } from 'axios';

import { error, fakeApi, session, VIEWER } from '../test/fakeApi.js';
import { ApiError, client, endSession, onUserChange, startSession, toApiError } from './client.js';

describe('errors', () => {
  test('keep the details the API sent', () => {
    const failure = new AxiosError('Request failed');
    failure.response = {
      status: 409,
      data: {
        error: {
          code: 'not_enough_stock',
          message: 'Only 5 left.',
          fields: { quantity: 'Too high' },
          request_id: 'abc',
        },
      },
    };

    const result = toApiError(failure);
    expect(result).toBeInstanceOf(ApiError);
    expect(result).toMatchObject({
      status: 409,
      code: 'not_enough_stock',
      message: 'Only 5 left.',
      fields: { quantity: 'Too high' },
      requestId: 'abc',
    });
  });

  test.each([
    ['no response', undefined],
    ['a proxy error page', { status: 502, data: '<html>Bad gateway</html>' }],
    ['an empty body', { status: 500, data: '' }],
  ])('say the API is unreachable for %s', (_name, response) => {
    const failure = new AxiosError('Network Error');
    failure.response = response;
    expect(toApiError(failure)).toMatchObject({ code: 'api_unreachable', fields: {} });
  });

  test('leave a cancelled request alone', () => {
    const cancelled = new CanceledError();
    expect(toApiError(cancelled)).toBe(cancelled);
  });
});

describe('an expired access token', () => {
  let users;

  beforeEach(() => {
    users = [];
    onUserChange((user) => users.push(user));
    startSession({ access_token: 'old', user: VIEWER });
  });

  afterEach(() => endSession());

  const needsNewToken = (config) =>
    config.headers.Authorization === 'Bearer new' ? [200, 'done'] : error(401, 'not_signed_in');

  test('is renewed once for all requests, and each request is sent again unchanged', async () => {
    const requests = fakeApi({
      'GET /a': needsNewToken,
      'POST /b': needsNewToken,
      'POST /auth/refresh': session(VIEWER, 'new'),
    });

    const answers = await Promise.all([client.get('/a'), client.get('/a'), client.post('/b', { n: 1 })]);

    expect(answers.map(({ data }) => data)).toEqual(['done', 'done', 'done']);
    expect(requests.filter(({ name }) => name === 'POST /auth/refresh')).toHaveLength(1);
    expect(requests.filter(({ name }) => name === 'POST /b').map(({ body }) => body)).toEqual([
      { n: 1 },
      { n: 1 },
    ]);
  });

  test('ends the session when the refresh is refused', async () => {
    const requests = fakeApi({
      'GET /a': error(401, 'not_signed_in'),
      'POST /auth/refresh': error(401, 'not_signed_in'),
    });
    await expect(client.get('/a')).rejects.toMatchObject({ status: 401 });
    expect(users.at(-1)).toBeNull();

    await client.get('/a').catch(() => {});
    expect(requests.at(-2)).toMatchObject({ name: 'GET /a', token: undefined });
  });

  test('keeps the session when the refresh fails for another reason', async () => {
    fakeApi({
      'GET /a': error(401, 'not_signed_in'),
      'POST /auth/refresh': error(503, 'database_unavailable'),
    });
    await expect(client.get('/a')).rejects.toMatchObject({ code: 'database_unavailable' });
    expect(users).toEqual([VIEWER]);
  });

  test('is not retried forever when the new token is refused too', async () => {
    const requests = fakeApi({
      'GET /a': error(401, 'not_signed_in'),
      'POST /auth/refresh': session(VIEWER, 'new'),
    });
    await expect(client.get('/a')).rejects.toMatchObject({ status: 401 });
    expect(requests).toHaveLength(3);
  });
});
