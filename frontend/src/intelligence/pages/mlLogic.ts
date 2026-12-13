/** Pure rules behind MachineLearning.vue, kept apart from the template so they can be tested. */
import type { StatItem } from '../components/StatStrip.vue'
import type { Brief } from '../components/TabBrief.vue'
import { NO_VALUE } from '../utils/format'

export interface ModelRow {
  key: string
  label: string
  kind: string
  gate: string
  trained_at: string | null
  state: 'trained' | 'never_trained' | 'blocked_on_data' | 'error'
  method: string | null
  rows: number | null
  quality: string | null
  baseline: { model_smape: number | null; naive_smape: number; n: number | null; basis: string | null } | null
  detail: string | null
}

export type DataRow = {
  doctype: string
  used_by: string
  rows: number | null
  state: 'populated' | 'empty' | 'absent'
}

/** The backend names the metric "sMAPE"; the page says what it measures. A note that only restates the method is not a quality. */
export function plainQuality(quality: string | null, method: string | null): string {
  if (!quality || (method && quality.toLowerCase().includes(method.replace(/_/g, ' ').toLowerCase()))) return NO_VALUE
  return quality.replace(/\bsMAPE\b/g, 'Forecast error')
}

/** Error of the model beside the same-weekday-last-week baseline on the same days, one decimal. */
export const baselinePct = (v: number | null) => (v === null ? NO_VALUE : `${v.toFixed(1)}%`)

/** A requirement of "None; ..." reads as an error; say what it means. */
export function gateLabel(gate: string): string {
  return gate.replace(/^None;\s*/i, 'No extra data needed: ')
}

export const STATE_SEVERITY: Record<ModelRow['state'], string> = {
  trained: 'low',
  never_trained: 'none',
  blocked_on_data: 'medium',
  error: 'critical',
}
export const STATE_LABEL: Record<ModelRow['state'], string> = {
  trained: 'Trained',
  never_trained: 'Never trained',
  blocked_on_data: 'Not enough data',
  error: 'Failed',
}

/** Binary: a model is either trained or it is not; the label beside the dot says which not. */
export const stateDot = (state: ModelRow['state']) => (state === 'trained' ? 'low' : 'high')

/** Methods arrive as code names (`linear_trend`); the page says them in words. */
export function methodLabel(method: string | null): string {
  if (!method) return NO_VALUE
  const words = method.replace(/_/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The verdict names the problem; the strip counts it and the exception rows name each case. */
export function mlBrief(models: ModelRow[], librariesMissing: string[], sources: DataRow[]): Brief {
  if (librariesMissing.length) return { severity: 'high', headline: 'Missing libraries are stopping models from training' }
  if (models.some((m) => m.state === 'error')) return { severity: 'high', headline: 'A model failed its last training run' }
  if (models.some((m) => m.state !== 'trained')) return { severity: 'medium', headline: 'Some models are not trained yet' }
  if (sources.some((r) => r.state === 'empty' || r.state === 'absent')) {
    return { severity: 'medium', headline: 'Every model is trained, but some source tables have no data' }
  }
  return { severity: 'none', headline: 'All models are trained on populated data' }
}

/** Each figure is judged against the total it could reach, which the payload carries. */
export function mlKpis(
  trained: number | null,
  total: number | null,
  sources: DataRow[],
  libraries: { name: string; version: string | null }[],
): StatItem[] {
  const populated = sources.filter((r) => r.state === 'populated').length
  const present = libraries.filter((l) => l.version).length
  return [
    {
      label: 'Models trained',
      value: trained,
      target: total,
      sublabel: trained == null || total == null ? 'Not measured' : `${trained} of ${total}`,
    },
    { label: 'Source tables with data', value: populated, target: sources.length, sublabel: `${populated} of ${sources.length}` },
    { label: 'ML libraries present', value: present, target: libraries.length, sublabel: `${present} of ${libraries.length}` },
  ]
}
