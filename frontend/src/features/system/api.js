import { client } from '../../api/client.js';

export async function fetchHealth({ signal }) {
  const { data } = await client.get('/health', { signal });
  return data;
}
