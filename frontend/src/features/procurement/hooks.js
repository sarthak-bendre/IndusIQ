import { client } from '../../api/client.js';
import { useRecordChange } from '../../lib/records.js';

export const useChooseQuotation = (path) =>
  useRecordChange((quotationId) => client.post(`${path}/quotations/${quotationId}/choose`));
