/** True when a stat item carries a figure; the field the strip prints is `amount`, `percent` or `value`, in that order of precedence. */
export function hasFigure(item: { amount?: number | null; percent?: number | null; value?: string | number | null }): boolean {
  if ('amount' in item) return item.amount != null
  if ('percent' in item) return item.percent != null
  // Pages format an unmeasured value to the dash before it reaches the strip.
  return item.value != null && item.value !== '-'
}
