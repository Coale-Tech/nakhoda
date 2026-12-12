import { parseSiteTimestamp } from '../../composables/useTimestamp.js'

/**
 * Single number, currency and date vocabulary for the intelligence dashboards,
 * following IBCS UN 1.2: one format org-wide.
 *
 * - Money is the standard currency format for its code (`Intl`, currency style):
 *   `₹34,69,659`, `$3,469,659`, `KSh 3,469,659`. INR follows the Indian standard:
 *   lakh and crore grouping (`₹34,69,659`) and `L`/`Cr` compact figures (`₹34.7L`);
 *   every other currency groups by thousands and compacts to `K`/`M`/`B`.
 *   A negative sign belongs to the number: `-₹5Cr`.
 * - Counts use the same prefixes without a unit: `13.5k`, `1.2m`.
 * - Variances are signed, and only variances carry a `+` (`fmtSigned`).
 * - Dates are ISO 8601: `2026-02-03`, month `2026-04`, `2026-02-03 14:30`,
 *   spans `2026-04-01..2026-11-29`.
 *
 * This module replaced six hand-rolled compact formatters that had four real
 * bugs between them:
 *
 * - `ExecutiveReports` hardcoded `$` on a company reporting another currency.
 * - `customerUtils`, `HRIntelligence` and `StrategicFinanceIntelligence` all
 *   tested `value >= 1_000_000` without `Math.abs`, so negative money fell
 *   through every branch and rendered raw and ungrouped.
 * - `ExecutiveReports` used `>` not `>=`, so exactly 1,000,000 skipped the
 *   compact branch.
 * - Three of them defaulted the currency to a hardcoded literal, which lies
 *   whenever the site's company currency differs.
 *
 * Digit grouping follows the currency: INR uses the Indian lakh/crore system, any
 * other currency uses thousands.
 */

/**
 * One absence marker for the whole vocabulary.
 *
 * Every formatter here returns this for `null`, `undefined` and non-finite
 * input. A real `0` is still rendered as `0`; only the absence of a measurement
 * becomes a dash. Dates, money and counts all agree on this: a payload missing a
 * field must never read as a confident measurement.
 */
export const NO_VALUE = '-'

/**
 * `Intl.NumberFormat` construction is roughly three orders of magnitude slower
 * than reuse, and these run inside table row loops. Memoised by option key.
 */
const cache = new Map<string, Intl.NumberFormat>()

function formatter(key: string, build: () => Intl.NumberFormat): Intl.NumberFormat {
	const hit = cache.get(key)
	if (hit) return hit
	const made = build()
	cache.set(key, made)
	return made
}

/** Grouped, at most `decimals` fraction digits (trailing zeros dropped). */
const grouped = (n: number, decimals: number) =>
	formatter(`g:${decimals}`, () => new Intl.NumberFormat('en-US', { maximumFractionDigits: decimals })).format(n)

/** Grouped, exactly `decimals` fraction digits. */
const fixed = (n: number, decimals: number) =>
	formatter(
		`f:${decimals}`,
		() => new Intl.NumberFormat('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }),
	).format(n)

/**
 * A value that prints as zero is zero. `Intl` keeps the sign of `-0` and of
 * `-0.3` rounded to whole units, so a flat month rendered as `-0` and read as a
 * loss. `digits` is the number of decimals the caller will print.
 */
function settle(n: number, digits: number): number {
	return Math.abs(n) < 0.5 * 10 ** -digits ? 0 : n
}

const PREFIXES = ['', 'k', 'm', 'b'] as const

/**
 * Scale a number to k / m / b so it keeps at most three integer digits.
 *
 * A value that rounds up across a boundary (999,950 to one decimal) moves to the
 * next prefix instead of printing `1000k`. `baseDecimals` is the precision used
 * below 1,000, where no prefix applies.
 */
function scale(n: number, decimals: number, baseDecimals = decimals): { value: number; prefix: string } {
	const abs = Math.abs(n)
	let tier = abs >= 1e9 ? 3 : abs >= 1e6 ? 2 : abs >= 1e3 ? 1 : 0
	const rounded = (t: number) => Number((abs / 1000 ** t).toFixed(t === 0 ? baseDecimals : decimals))
	if (tier < 3 && rounded(tier) >= 1000) tier += 1
	return { value: n < 0 ? -rounded(tier) : rounded(tier), prefix: PREFIXES[tier] }
}

/**
 * ISO 4217 is three letters. Anything else is not a currency code.
 *
 * Exported because components that hand-roll their own `Intl.NumberFormat` --
 * the 13-week cash flow surfaces do, deliberately, for `en-KE` grouping --
 * need the same guard. Without it a bad value reaches `Intl` and takes the
 * whole dashboard down with "Invalid currency code".
 */
export function safeCurrency(currency: string | undefined | null): string | null {
	if (!currency) return null
	const code = currency.trim().toUpperCase()
	return /^[A-Z]{3}$/.test(code) ? code : null
}

export interface MoneyOptions {
	/** Compact notation (`₹34.7L`, `$3.5M`). Use where width is constrained. */
	compact?: boolean
}

/** Locale whose grouping is the accepted standard for a currency; the rest group by thousands. */
const MONEY_LOCALE: Record<string, string> = { INR: 'en-IN', KES: 'en-KE' }

function moneyFormat(code: string | null, compact: boolean): Intl.NumberFormat {
	const locale = (code && MONEY_LOCALE[code]) || 'en-US'
	return formatter(`m:${locale}:${code}:${compact}`, () =>
		new Intl.NumberFormat(locale, {
			...(code ? { style: 'currency', currency: code } : {}),
			...(compact ? { notation: 'compact', minimumFractionDigits: 0, maximumFractionDigits: 1 } : { minimumFractionDigits: 0, maximumFractionDigits: 0 }),
		}),
	)
}

/**
 * Money for display in the currency's standard format. Handles negatives, zero and
 * nullish input.
 *
 * `currency` is the company currency reported by the server. When it is missing
 * the number is still formatted, bare. When it is present but not an ISO code the
 * raw string is used as the unit, so an unexpected code degrades to `XYZ 316.9`
 * rather than throwing or silently printing the wrong currency.
 */
export function formatMoney(
	value: number | null | undefined,
	currency: string | null | undefined,
	options: MoneyOptions = {},
): string {
	if (!Number.isFinite(value)) return NO_VALUE
	const compact = options.compact ?? false
	const iso = safeCurrency(currency)
	const n = settle(value as number, compact ? 1 : 0)
	// Intl compacts INR past 1,000 crore to `1.2KCr`; the full lakh/crore grouping reads better there.
	if (iso) return moneyFormat(iso, compact && !(iso === 'INR' && Math.abs(n) >= 1e10)).format(n)
	const unit = (currency ?? '').trim()
	const text = moneyFormat(null, compact).format(n)
	// U+00A0 between unit and number so the two never wrap apart.
	return unit ? `${unit}\u00a0${text}` : text
}

export interface CountOptions {
	compact?: boolean
	decimals?: number
}

/** Plain numbers: headcount, lead counts, order counts. */
export function formatCount(value: number | null | undefined, options: CountOptions = {}): string {
	if (!Number.isFinite(value)) return NO_VALUE
	const compact = options.compact ?? false
	const decimals = options.decimals ?? (compact ? 1 : 0)
	const n = settle(value as number, decimals)
	if (!compact) return grouped(n, decimals)
	const { value: scaled, prefix } = scale(n, decimals)
	return `${grouped(scaled, decimals)}${prefix}`
}

/**
 * Cash-runway sublabel. `financial_intelligence.py` returns `999` months when
 * net burn is zero or negative -- a flag for "not consuming cash", not a
 * measurement. Naming that beats inventing an 82-year forecast to the day: a
 * caller that multiplied this by 30 and labelled it "days" once rendered
 * "29970 days runway" as fact. Single source of truth so every caller that
 * surfaces `runway_months` gets the same sentinel handling for free.
 */
export function cashRunwayLabel(months: number | null | undefined): string | undefined {
	if (months === null || months === undefined || !Number.isFinite(months)) return undefined
	if (months >= 999) return 'no net cash burn'
	return `${formatCount(months, { decimals: 1 })} months runway`
}

/**
 * Percentages already expressed on a 0-100 scale, which is how every endpoint
 * on this surface returns them.
 */
export function formatPercent(value: number | null | undefined, decimals = 1): string {
	if (!Number.isFinite(value)) return NO_VALUE
	return `${fixed(settle(value as number, decimals), decimals)}%`
}

/**
 * The names dashboard code imports. Same output as the primitives above; the
 * difference is the input, which is what a payload actually holds: a number, a
 * numeric string ("74.67" from a Data field) or nothing. Hand-rolled
 * `toLocaleString`, `.toFixed` and template strings are what put `2,81,38,168.84`
 * beside `28,138,169`, `3763` beside `3,763`, `74.67` beside `74.7%` and "1 days"
 * on one screen. Money is whole units (compact or exact), counts are grouped,
 * percentages carry one decimal, durations are pluralised.
 */
export type Numeric = number | string | null | undefined

function toNumber(value: Numeric): number | undefined {
	const n = typeof value === 'string' && value.trim() !== '' ? Number(value) : value
	return typeof n === 'number' && Number.isFinite(n) ? n : undefined
}

export function fmtMoney(value: Numeric, currency: string | null | undefined, options?: MoneyOptions): string {
	return formatMoney(toNumber(value), currency, options)
}

/** Abbreviated count or amount without a unit: `1.2m`, `340k`, `950`. */
export function fmtCompact(value: Numeric): string {
	return formatCount(toNumber(value), { compact: true })
}

export function fmtInt(value: Numeric): string {
	return formatCount(toNumber(value))
}

export function fmtPct(value: Numeric, decimals = 1): string {
	return formatPercent(toNumber(value), decimals)
}

export interface SignedOptions {
	/** Unit appended to the figure: `%` (default), `pp` for percentage points, `''` for a bare number. */
	unit?: '%' | 'pp' | ''
	/** Fraction digits; one by default. */
	digits?: number
}

/**
 * A variance: `+5.2%`, `-3.1%`, `0.0%`, or `-` when there is nothing to compare.
 * The only place a `+` is printed (IBCS UN 1.2, UN 4.1). A value that rounds to
 * zero is `0.0%`, never `+0.0%` or `-0.0%`.
 */
export function fmtSigned(value: Numeric, opts: SignedOptions = {}): string {
	const { unit = '%', digits = 1 } = opts
	const n = toNumber(value)
	if (n === undefined) return NO_VALUE
	const s = settle(n, digits)
	return `${s > 0 ? '+' : s < 0 ? '-' : ''}${fixed(Math.abs(s), digits)}${unit}`
}

/**
 * A period comparison as Insights prints it: arrow for direction, magnitude without a sign
 * (`↑ 5.2%`, `↓ 14.8%`). Zero is `0.0%` with no arrow; nothing to compare is `-`.
 */
export function fmtChange(value: Numeric, opts: SignedOptions = {}): string {
	const { unit = '%', digits = 1 } = opts
	const n = toNumber(value)
	if (n === undefined) return NO_VALUE
	const s = settle(n, digits)
	return `${s > 0 ? '\u2191 ' : s < 0 ? '\u2193 ' : ''}${fixed(Math.abs(s), digits)}${unit}`
}

/** What a scenario code means in a comparison caption. */
export const DELTA_BASIS_TEXT = { PY: 'vs prior year', PL: 'vs plan', FC: 'vs forecast' } as const

/**
 * `1 day`, `62 days`, or `-` when absent. Rounds first so 0.6 reads as "1 day", not "1 days".
 * Averages (DSO, DPO, DIO) pass `decimals = 1` so prose and tiles agree on `35.7 days`.
 */
export function fmtDays(value: Numeric, decimals = 0): string {
	const n = toNumber(value)
	if (n === undefined) return NO_VALUE
	const days = Number(n.toFixed(decimals)) || 0
	const text = decimals > 0 ? fixed(days, decimals) : formatCount(days)
	return `${text} ${Math.abs(days) === 1 ? 'day' : 'days'}`
}

/**
 * Dates, for the same reason as the numbers above: there were thirteen
 * hand-rolled `formatDate` helpers on this surface diverging on three axes at
 * once, so one timestamp rendered three different ways depending on which
 * dashboard you were looking at.
 *
 * - Locale: `en-KE` in five files, `en-US` in three, browser default in two.
 * - Missing value: `'-'`, `''`, `'N/A'`, `'TBD'` and `'Never'` were all in use.
 * - Time: four included it, the rest did not, with no pattern to which.
 *
 * ISO 8601 (`YYYY-MM-DD`) is the one shape: it is unambiguous for any reader
 * and sorts as text, which matters when an auditor and a CFO read the same
 * finding and `3/2/2026` means two different days depending on who is looking.
 * Built from the local calendar fields, not `toISOString`, so a timestamp does
 * not roll to the neighbouring day through UTC.
 */
const pad = (n: number) => String(n).padStart(2, '0')
const ymd = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export type DateInput = string | Date | null | undefined

function parse(value: DateInput): Date | null {
	if (!value) return null
	// A Frappe timestamp ("2026-08-16 21:33:29") is naive and written in the SITE's
	// timezone; `new Date()` would read it in the browser's, which put a site's
	// "Last trained" hours in the future for a reader in another zone.
	// `parseSiteTimestamp` converts it by the zone in the boot payload and falls back to
	// browser-local without one. A date-only value has no clock to shift and is read as
	// local midnight, so reading it back through local fields returns the same day.
	const d =
		value instanceof Date
			? value
			: value.length > 10
				? parseSiteTimestamp(value)
				: new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T00:00:00` : value)
	// `new Date('not a date')` yields Invalid Date, which prints as the literal
	// string "NaN-NaN-NaN". That is worse than a dash.
	return d && !Number.isNaN(d.getTime()) ? d : null
}

/** Full date: `2026-02-03`. The default for table cells and detail rows. */
export function formatDate(value: DateInput): string {
	const d = parse(value)
	return d ? ymd(d) : NO_VALUE
}

/** The name dashboard code imports for a date: always `2026-02-03`. */
export const fmtDate = formatDate

/** A `{start, end}` window as `2026-04-01..2026-11-29`; empty when either end is missing. */
export function formatPeriodRange(period: { start?: string | null; end?: string | null } | null | undefined): string {
	return period?.start && period?.end ? `${formatDate(period.start)}..${formatDate(period.end)}` : ''
}

/** ERPNext fiscal year name as a label: `2627` or `2026-2027` becomes `FY 2026-27`; anything else passes through. */
export function formatFiscalYear(name: string | null | undefined): string {
	if (!name) return NO_VALUE
	const short = /^(\d{2})(\d{2})$/.exec(name)
	if (short) return `FY 20${short[1]}-${short[2]}`
	const long = /^(\d{4})\D+(\d{4})$/.exec(name)
	if (long) return `FY ${long[1]}-${long[2].slice(2)}`
	return `FY ${name}`
}

/**
 * Date and time: `2026-02-03 14:30`, 24-hour. Only where the clock time carries
 * meaning, such as a "last updated" stamp on live figures.
 */
export function formatDateTime(value: string | null | undefined): string {
	const d = parse(value)
	return d ? `${ymd(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}` : NO_VALUE
}

/**
 * An "as of" stamp: a date-only value stays a date (through `formatDateTime` it
 * would read "00:00"), a full timestamp keeps its time. Empty when absent.
 */
export function formatAsOf(value: string | null | undefined): string {
	if (!value) return ''
	return value.length <= 10 ? formatDate(value) : formatDateTime(value)
}

/**
 * Axis labels: `02-03`. Drops the year because chart axes repeat it on every
 * tick, where it costs width and tells the reader nothing.
 */
export function formatDateShort(value: string | null | undefined): string {
	const d = parse(value)
	return d ? `${pad(d.getMonth() + 1)}-${pad(d.getDate())}` : NO_VALUE
}

/** Month key `2026-04`. A date-only string (no clock) so the site-zone shift in `parse` never rolls it back a month. */
export function formatMonth(value: string | null | undefined): string {
	const d = parse(value && /^\d{4}-\d{2}$/.test(value) ? `${value}-01` : value)
	return d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}` : NO_VALUE
}

/**
 * Relative age for recency lists such as chat history, where "2h ago" is what
 * the reader actually wants. Falls back to the absolute form once relative
 * stops being useful.
 */
export function formatRelative(value: string | null | undefined): string {
	const d = parse(value)
	if (!d) return NO_VALUE
	const diff = Date.now() - d.getTime()
	if (diff < 0) return formatDate(value)
	if (diff < 60_000) return 'Just now'
	if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`
	if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`
	if (diff < 604_800_000) return `${Math.floor(diff / 86_400_000)}d ago`
	return formatDate(value)
}

/**
 * Narrow an untyped payload field to a number, or to absent.
 *
 * Many endpoints are consumed as `Record<string, unknown>`, so their fields
 * arrive as `unknown`. Removing the `|| 0` guards at the call sites exposed
 * that: the raw field could no longer be handed straight to a component
 * expecting `string | number`.
 *
 * A guard rather than a cast, so a string or an object in the payload becomes
 * absent instead of being asserted into a number the value never was. `NaN` and
 * the infinities are absent too, since none of them is a measurement.
 */
export function asNumber(value: unknown): number | undefined {
	return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}
