import { describe, expect, it } from 'vitest'
import { mlKpis } from './mlLogic'

describe('the models-trained figure is not measured when the payload has no count', () => {
  it('is null with "Not measured", never 0 of 0', () => {
    const [trained] = mlKpis(null, null, [], [])
    expect(trained).toMatchObject({ label: 'Models trained', value: null, target: null, sublabel: 'Not measured' })
  })

  it('a real zero stays a zero', () => {
    const [trained] = mlKpis(0, 2, [], [])
    expect(trained).toMatchObject({ value: 0, target: 2, sublabel: '0 of 2' })
  })
})
