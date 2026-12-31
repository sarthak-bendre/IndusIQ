import FormField from '../../components/FormField.jsx';

/** categories: those in the report, as [{ name }]. One that was chosen before stays on the list. */
export default function CategoryFilter({ categories, value = '', setFilters }) {
  const names = [...new Set([...categories.map(({ name }) => name), value])].filter(Boolean).sort();
  return (
    <div className="w-60">
      <FormField
        label="Category"
        value={value}
        options={[{ value: '', label: 'All' }, ...names.map((name) => ({ value: name, label: name }))]}
        onChange={(event) => setFilters({ category: event.target.value })}
      />
    </div>
  );
}
