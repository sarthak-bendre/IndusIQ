import { useList } from '../../lib/records.js';

/** Choices for a warehouse drop-down. firstLabel is the choice that means none. */
export function useWarehouseOptions(firstLabel, params) {
  const { data } = useList('/warehouses', { page_size: 100, ...params });
  const warehouses = data?.items ?? [];
  return [
    { value: '', label: firstLabel },
    ...warehouses.map(({ warehouse_id: id, warehouse_code: code, warehouse_name: name }) => ({
      value: String(id),
      label: `${code}, ${name}`,
    })),
  ];
}
