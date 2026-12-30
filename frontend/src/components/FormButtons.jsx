import Button from './Button.jsx';
import ErrorMessage from './ErrorMessage.jsx';

/** The end of a form that fills a page: what is wrong with it as a whole, then its buttons. */
export default function FormButtons({ error, confirm, isBusy, onCancel }) {
  return (
    <div className="mt-8 max-w-prose space-y-5">
      <ErrorMessage>{error?.message}</ErrorMessage>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={isBusy}>
          {confirm}
        </Button>
        <Button look="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}
