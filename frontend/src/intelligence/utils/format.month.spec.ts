import { afterEach, describe, expect, it, vi } from 'vitest'

// The site zone (boot.time_zone) is read once per module load, so each case loads format.ts afresh.
describe('formatMonth with a site zone ahead of the browser', () => {
	const tz = process.env.TZ
	afterEach(() => {
		process.env.TZ = tz
		Reflect.deleteProperty(window, 'boot')
		vi.resetModules()
	})

	it('keeps a month key in its own month', async () => {
		vi.resetModules()
		process.env.TZ = 'UTC'
		Object.assign(window, { boot: { time_zone: 'Asia/Kolkata' } })
		const { formatMonth } = await import('./format')
		expect(formatMonth('2026-04')).toBe('2026-04')
		expect(formatMonth('2025-12')).toBe('2025-12')
	})
})
