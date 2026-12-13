/** A ranking shows its first `limit` rows until the reader expands it (pair with ShowAllRow). All rows are shown once expanded. */
export function capRows<T>(rows: readonly T[], expanded: boolean, limit: number): T[] {
	return expanded ? [...rows] : rows.slice(0, limit)
}

/** Section hint that says how much of the ranking is on screen: "USD; largest first; top 5 of 15". */
export function rankingHint(base: string, total: number, limit: number, expanded: boolean): string {
	return !expanded && total > limit ? `${base}; top ${limit} of ${total}` : base
}
