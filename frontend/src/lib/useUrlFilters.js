import { useSearchParams } from 'react-router';

/** Keep filters and the page number in the URL, so a filtered list can be linked to. */
export function useUrlFilters() {
  const [params, setParams] = useSearchParams();

  function setFilters(changes) {
    setParams(
      (current) => {
        // A changed filter gives a different list, so start at its first page.
        if (!('page' in changes)) current.delete('page');
        for (const [name, value] of Object.entries(changes)) {
          if (value) current.set(name, value);
          else current.delete(name);
        }
        return current;
      },
      { replace: true },
    );
  }

  return [Object.fromEntries(params), setFilters];
}
