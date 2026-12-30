/** Shows nothing until there is a message, then announces it to screen readers. */
export default function ErrorMessage({ children }) {
  return (
    <div role="alert">
      {children && (
        <p className="border-l-4 border-lamp-red bg-white px-4 py-3 font-medium">{children}</p>
      )}
    </div>
  );
}
