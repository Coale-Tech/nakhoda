import { formatDate } from '../../utils/format'

const DAY_MS = 86_400_000
/** A forecast is built from today's balance and projects from tomorrow; past this many days old it no longer describes the coming weeks. */
export const STALE_AFTER_DAYS = 1

const utcDay = (iso: string): number | null => {
	const ms = Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
	return Number.isNaN(ms) ? null : Math.floor(ms / DAY_MS)
}

/** Warning when the forecast's first day is more than a day behind `today` (ISO date); empty when current or when it has no dates. */
export function staleForecastNote(forecast: ReadonlyArray<{ date?: string }> | null | undefined, today: string): string {
	const first = forecast?.[0]?.date
	const start = first ? utcDay(first) : null
	const now = utcDay(today)
	if (start == null || now == null) return ''
	// The first forecast day is the day after it was generated.
	const age = now - (start - 1)
	return age > STALE_AFTER_DAYS
		? `This forecast was built on ${formatDate(new Date((start - 1) * DAY_MS).toISOString().slice(0, 10))}, ${age} days ago. Refresh before relying on it.`
		: ''
}
