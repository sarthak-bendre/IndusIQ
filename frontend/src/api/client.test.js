import { AxiosError, CanceledError } from 'axios';

import { ApiError, toApiError } from './client.js';

test('keeps the details the API sent', () => {
  const error = new AxiosError('Request failed');
  error.response = {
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

  const result = toApiError(error);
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
])('says the API is unreachable for %s', (_name, response) => {
  const error = new AxiosError('Network Error');
  error.response = response;
  expect(toApiError(error)).toMatchObject({ code: 'api_unreachable', fields: {} });
});

test('leaves a cancelled request alone', () => {
  const cancelled = new CanceledError();
  expect(toApiError(cancelled)).toBe(cancelled);
});
