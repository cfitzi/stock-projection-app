/** The key an item is kept under in the frontend: one per country and material. */
export function itemKey(item: { country_id: string; material_id: string }): string {
  return `${item.country_id}|${item.material_id}`;
}
