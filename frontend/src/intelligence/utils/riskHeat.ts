/** Risk heat map: band scale, risk placement and cell colour. Limits come from the payload, never from the page. */
export const BAND_ORDER = ['low', 'medium', 'high', 'critical'] as const

export interface RiskBandLimits {
  [band: string]: { min: number; max: number } | undefined
}
export interface RiskMatrixEntry {
  /** null: the likelihood could not be measured; the risk is listed but not placed on the grid. */
  probability: number | null
  impact: number
  risk_category?: string | null
}
export interface HeatBand {
  key: string
  label: string
  max: number
  mid: number
}

export function heatBandsFrom(limits?: RiskBandLimits | null): HeatBand[] {
  if (!limits) return []
  return BAND_ORDER.flatMap((k) => {
    const b = limits[k]
    return b ? [{ key: k, label: k[0].toUpperCase() + k.slice(1), max: b.max, mid: (b.min + b.max) / 2 }] : []
  })
}

/** Index of the band holding a value; values above the top limit fall in the top band. */
export function bandIndexOf(bands: HeatBand[], v: number): number {
  const i = bands.findIndex((b) => v <= b.max)
  return i === -1 ? bands.length - 1 : i
}

/**
 * Likelihood rows run high to low. An empty cell takes the band of its two band midpoints multiplied, as the
 * server scores a risk; a cell that holds risks takes the worst of their own server categories, so a chip never
 * sits on a colour that disagrees with its dot in the list.
 */
export function buildHeat<T extends RiskMatrixEntry>(bands: HeatBand[], matrix: T[]) {
  const register = matrix.map((r, i) => ({
    ...r,
    n: i + 1,
    row: r.probability == null ? -1 : bandIndexOf(bands, r.probability),
    col: bandIndexOf(bands, r.impact),
  }))
  const rows = [...bands].reverse().map((pb, i) => {
    const row = bands.length - 1 - i
    return {
      label: pb.label,
      cells: bands.map((ib, col) => {
        const risks = register.filter((r) => r.row === row && r.col === col)
        const worst = Math.max(-1, ...risks.map((r) => BAND_ORDER.indexOf(String(r.risk_category).toLowerCase() as never)))
        return {
          key: `${pb.key}-${ib.key}`,
          severity: worst >= 0 ? BAND_ORDER[worst] : bands[bandIndexOf(bands, (pb.mid * ib.mid) / 100)].key,
          risks,
        }
      }),
    }
  })
  return { register, rows }
}
