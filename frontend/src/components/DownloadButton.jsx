import { useMutation } from '@tanstack/react-query';

import { client } from '../api/client.js';
import Button from './Button.jsx';
import ErrorMessage from './ErrorMessage.jsx';

/** A plain link cannot send the access token, so the page fetches the file and hands it to the browser. */
async function download({ path, params }) {
  const { data, headers } = await client.get(path, { params, responseType: 'blob' });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(data);
  link.download = /filename="(.+?)"/.exec(headers['content-disposition'])?.[1] ?? 'export.csv';
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function DownloadButton({ path, params }) {
  const file = useMutation({ mutationFn: download });
  return (
    <div>
      <Button look="secondary" disabled={file.isPending} onClick={() => file.mutate({ path, params })}>
        Download for Excel
      </Button>
      {file.isError && <ErrorMessage>The file could not be made. Try again.</ErrorMessage>}
    </div>
  );
}
