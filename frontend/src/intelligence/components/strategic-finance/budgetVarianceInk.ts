/** Variance colour from the backend's `favorable` flag (income above budget / expense within budget): red only when adverse. */
export const varianceInk = (_percentage?: number | null, favorable?: boolean | null) => {
	if (favorable === true) return 'text-pos'
	if (favorable === false) return 'text-neg'
	return 'text-ink-gray-9'
}

/** Bar fill: same verdict as the ink; neutral grey when there is no flag. */
export const deptBarFill = (favorable?: boolean | null) =>
	favorable === true ? 'bg-surface-green-3' : favorable === false ? 'bg-surface-red-5' : 'bg-surface-gray-5'
