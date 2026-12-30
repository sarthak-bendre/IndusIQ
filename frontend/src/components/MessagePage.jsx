/** A whole page that says one thing, such as "not found". */
export default function MessagePage({ title, children }) {
  return (
    <div className="max-w-prose">
      <h1 className="wide-heading text-3xl">{title}</h1>
      <p className="mt-3 text-ink-soft">{children}</p>
    </div>
  );
}
