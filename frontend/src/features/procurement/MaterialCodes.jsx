const SHOWN = 3;

/** The first few material codes of a document, for a table cell. */
export default function MaterialCodes({ codes }) {
  return (
    <>
      {codes.slice(0, SHOWN).map((code) => (
        <p key={code}>{code}</p>
      ))}
      {codes.length > SHOWN && <p className="text-ink-soft">and {codes.length - SHOWN} more</p>}
    </>
  );
}
