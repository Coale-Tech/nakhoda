/**
 * Item group and category names arrive with a stray space before a comma
 * ("Food & Beverages , Cleaning"), and stock sitting on the ERP root group is
 * named "All Item Groups", which reads as a group of everything.
 */
export const tidyName = (name: unknown): string => {
  const s = String(name ?? '').replace(/\s+,/g, ',')
  return s === 'All Item Groups' ? 'No item group' : s
}
