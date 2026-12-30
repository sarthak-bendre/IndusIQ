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
  if (axios.isCancel(error)) return error;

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

client.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(toApiError(error)),
);
