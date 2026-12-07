import { describe, expect, it } from 'vitest'
import { chatAgent, INTELLIGENCE_DASHBOARDS } from './dashboards'

describe('chatAgent', () => {
	it('opens the dashboard’s own agent', () => {
		expect(chatAgent('FinancialIntelligence')).toEqual({
			name: 'nakhoda/Financial Intelligence',
			label: 'Chat · Finance',
		})
	})

	it('falls back to the General agent off the dashboards', () => {
		expect(chatAgent('Ask')).toEqual({ name: 'nakhoda/General Intelligence', label: 'Chat' })
	})

	it('names an agent for every dashboard', () => {
		for (const d of INTELLIGENCE_DASHBOARDS) expect(chatAgent(d.route).name).toMatch(/^nakhoda\/\w+ Intelligence$/)
	})
})
