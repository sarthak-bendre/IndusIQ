import axios from 'axios';

/** A failed request, in the API's error format. */
export class ApiError extends Error {
  constructor({ status = null, code, message, fields = {}, requestId = null }) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.requestId = requestId;
  }
}

export function toApiError(error) {
  // A cancelled request is not a failure; TanStack Query needs to see it unchanged.
  if (axios.isCancel(error) || error instanceof ApiError) return error;

  const status = error.response?.status ?? null;
  const detail = error.response?.data?.error;
  if (detail?.code) {
    return new ApiError({
      status,
      code: detail.code,
      message: detail.message,
      fields: detail.fields,
      requestId: detail.request_id,
    });
  }
  return new ApiError({ status, code: 'api_unreachable', message: 'The API is not answering.' });
}

export const client = axios.create({ baseURL: '/api', timeout: 15_000 });

// The access token lives only here, in memory. The browser keeps the refresh token in a cookie
// that JavaScript cannot read, so a page reload asks for a new access token.
let accessToken = null;
let reportUser = () => {};
let refreshInProgress = null;

/** Called with the user after each login or refresh, and with null when the session ends. */
export function onUserChange(callback) {
  reportUser = callback;
}

export function startSession({ access_token: token, user }) {
  accessToken = token;
  reportUser(user);
}

export function endSession() {
  accessToken = null;
  reportUser(null);
}

async function requestNewToken() {
  const { data } = await client.post('/auth/refresh', null, { isAuthCall: true });
  startSession(data);
}

/**
 * Get a new access token. A refresh token works once, and sending it twice ends the session, so
 * requests share one refresh, and browser tabs take turns.
 */
export function refreshSession() {
  refreshInProgress ??= (
    navigator.locks
      ? navigator.locks.request('indusiq-refresh', requestNewToken)
      : requestNewToken()
  ).finally(() => {
    refreshInProgress = null;
  });
  return refreshInProgress;
}

client.interceptors.request.use((config) => {
  if (accessToken && !config.isAuthCall) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  return config;
});

client.interceptors.response.use(undefined, async (error) => {
  const { config, response } = error;
  if (response?.status !== 401 || config.isAuthCall || config.isRetry) {
    throw toApiError(error);
  }
  try {
    await refreshSession();
  } catch (refreshError) {
    // Only a refusal ends the session. If the API is down, the user stays signed in.
    if (refreshError.status === 401) endSession();
    throw refreshError;
  }
  return client({ ...config, isRetry: true });
});
