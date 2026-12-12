import { describe, expect, it } from 'vitest'
import { hasPriorYear, withPriorYear } from './format'

type Row = { period: string; v: number | null }

describe('withPriorYear', () => {
	const pick = (r: Row) => r.v

	it('joins on the aligned month and signs the variance as actual less prior year', () => {
		const rows = withPriorYear(
			[{ period: '2026-01', v: 10 }, { period: '2026-02', v: 4 }],
			[{ period: '2026-01', v: 6 }, { period: '2026-02', v: 9 }],
			pick,
			pick,
		)
		expect(rows).toEqual([
			{ period: '2026-01', AC: 10, PY: 6, 'ΔPY': 4 },
			{ period: '2026-02', AC: 4, PY: 9, 'ΔPY': -5 },
		])
	})

	it('leaves a month with no prior-year figure as a gap, not a zero', () => {
		const rows = withPriorYear([{ period: '2026-03', v: 7 }], [{ period: '2026-01', v: 1 }], pick, pick)
		expect(rows[0]).toEqual({ period: '2026-03', AC: 7, PY: null, 'ΔPY': null })
		expect(hasPriorYear(rows)).toBe(false)
	})

	it('treats a missing prior-year list as no comparison', () => {
		const rows = withPriorYear([{ period: '2026-01', v: 7 }], undefined, pick, pick)
		expect(hasPriorYear(rows)).toBe(false)
	})
})
