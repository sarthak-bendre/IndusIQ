import { useId, useState } from 'react';

const BOX =
  'block w-full rounded-sm border border-ink-soft bg-white px-3 text-ink aria-invalid:border-lamp-red';

/**
 * A label, an input and its error. Pass options for a drop-down list, or suggestions for a text
 * box that offers values: both are lists of { value, label }. Pass rows for longer text.
 */
export default function FormField({ label, hint, error, type = 'text', options, suggestions, rows, ...input }) {
  const id = useId();
  const [isVisible, setIsVisible] = useState(false);
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ');
  const shared = {
    id,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': describedBy || undefined,
    className: `${BOX} ${rows ? 'py-2.5' : 'h-11'}`,
    ...input,
  };

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      {options ? (
        // Drawn again when the choices arrive, because a value cannot be selected before its choice exists.
        <select key={options.length} {...shared}>
          {options.map(({ value, label: text }) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
      ) : rows ? (
        <textarea rows={rows} {...shared} />
      ) : (
        <div className="relative">
          <input
            {...shared}
            type={type === 'password' && isVisible ? 'text' : type}
            list={suggestions && `${id}-list`}
          />
          {suggestions && (
            <datalist id={`${id}-list`}>
              {suggestions.map(({ value, label: text }) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </datalist>
          )}
          {type === 'password' && (
            <button
              type="button"
              aria-label={isVisible ? 'Hide password' : 'Show password'}
              onClick={() => setIsVisible(!isVisible)}
              className="absolute inset-y-0 right-0 cursor-pointer bg-transparent px-3 text-sm font-medium text-layout"
            >
              {isVisible ? 'Hide' : 'Show'}
            </button>
          )}
        </div>
      )}
      {hint && (
        <p id={`${id}-hint`} className="mt-1.5 text-sm text-ink-soft">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="mt-1.5 text-sm font-medium text-error">
          {error.message}
        </p>
      )}
    </div>
  );
}
