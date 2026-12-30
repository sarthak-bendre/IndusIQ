import { Link } from 'react-router';

import MessagePage from './MessagePage.jsx';

export default function NotFoundPage() {
  return (
    <MessagePage title="There is no page at this address">
      Check the address, or{' '}
      <Link to="/" className="text-link">
        go to the start page
      </Link>
      .
    </MessagePage>
  );
}
