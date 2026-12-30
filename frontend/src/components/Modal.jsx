import { useId, useLayoutEffect, useRef } from 'react';

/** Uses the browser's own dialog, which keeps focus inside and closes on Escape. */
export default function Modal({ title, onClose, children }) {
  const dialog = useRef(null);
  const titleId = useId();

  // A layout effect closes the dialog while it is still on the page. Only then does the browser
  // give focus back to the button that opened it.
  useLayoutEffect(() => {
    const element = dialog.current;
    element.showModal();
    return () => element.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-sm bg-floor p-6 text-left text-ink backdrop:bg-ink/60 md:p-8"
    >
      <h2 id={titleId} className="wide-heading mb-5 text-2xl">
        {title}
      </h2>
      {children}
    </dialog>
  );
}
