import '@testing-library/jest-dom/vitest';

// jsdom has the dialog element but cannot open it.
HTMLDialogElement.prototype.showModal ??= function showModal() {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function close() {
  this.open = false;
};
