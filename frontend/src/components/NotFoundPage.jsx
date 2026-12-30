import { Link } from 'react-router';

export default function NotFoundPage() {
  return (
    <div className="max-w-prose">
      <h1 className="wide-heading text-3xl">There is no page at this address</h1>
      <p className="mt-3 text-ink-soft">
        Check the address, or{' '}
        <Link to="/" className="font-semibold text-layout underline underline-offset-4">
          go to the start page
        </Link>
        .
      </p>
    </div>
  );
}
