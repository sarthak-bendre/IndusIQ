import '@testing-library/jest-dom/vitest';
import { configure } from '@testing-library/react';

// The usual 1 second is too short on a busy PC. Passing tests do not get slower.
configure({ asyncUtilTimeout: 5000 });

// jsdom has the dialog element but cannot open it.
HTMLDialogElement.prototype.showModal ??= function showModal() {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function close() {
  this.open = false;
};

// jsdom has no layout, so it cannot scroll.
window.scrollTo = () => {};
