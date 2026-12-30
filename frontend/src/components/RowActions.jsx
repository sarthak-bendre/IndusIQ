import Button from './Button.jsx';

/**
 * The buttons at the end of a table row: { Edit: onClick, Deactivate: onClick }. The spoken name
 * includes the record, because "Edit" alone repeats on every row.
 */
export default function RowActions({ name, actions }) {
  return (
    <div className="flex gap-5">
      {Object.entries(actions).map(([label, onClick]) => (
        <Button key={label} look="text" onClick={onClick} aria-label={`${label} ${name}`}>
          {label}
        </Button>
      ))}
    </div>
  );
}
