import { formatDate } from '../../utils/format'
import type { StatItem } from '../StatStrip.vue'
import type { ForexData, ForexExposureRow } from './types'

/** Unrealised gain or loss: the rate date is part of the figure; a missing rate is a dash, never a zero gain. */
export function unrealisedItem(data: ForexData): StatItem {
	const unrealised = data.net_unrealized
	const unrated = data.unrated_currencies ?? []
	const basis = data.rates_as_of ? `At rates of ${formatDate(data.rates_as_of)}` : 'No exchange rate on file'
	return {
		label: 'Unrealised gain or loss',
		amount: unrealised ?? null,
		sublabel: unrated.length ? `${basis}; not measured: ${unrated.join(', ')}` : basis,
		tone: unrealised != null && unrealised < 0 ? 'neg' : undefined,
	}
}

/** The rate cell: the rate with its date, or "Not measured" when the currency has no exchange rate. */
export function rateText(row: Pick<ForexExposureRow, 'current_rate' | 'rate_date'>): string {
	if (row.current_rate == null) return 'Not measured'
	return row.rate_date ? `${row.current_rate} (${formatDate(row.rate_date)})` : String(row.current_rate)
}
