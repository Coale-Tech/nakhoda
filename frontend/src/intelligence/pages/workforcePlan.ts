/** Pure logic behind the People page's "Approved positions and gaps" panel (check H5). */
import { formatDate, NO_VALUE } from '../utils/format'

export interface PlanRow {
  designation?: string | null
  /** Null when the Staffing Plan names no department: it speaks for the designation company-wide. */
  department?: string | null
  approved?: number | null
  filled?: number | null
  /** Approved minus filled; negative when the position is over-filled. */
  gap?: number | null
}

export interface PlanWindow {
  name: string
  department?: string | null
  from_date: string
  to_date: string
}

export interface WorkforcePlan {
  available?: boolean
  plans?: PlanWindow[]
  rows?: PlanRow[]
  approved_positions?: number | null
  filled_positions?: number | null
  open_positions?: number | null
  over_filled?: number | null
  /** Why there is no plan, when `available` is false. */
  note?: string | null
}

export const NO_PLAN_HEADLINE = 'No active staffing plan'

/** "3" for an open position, "0" when met, "over by 2" when over-filled; never a negative number. */
export function gapText(row: PlanRow): string {
  const gap = row.gap
  if (gap == null || !Number.isFinite(gap)) return NO_VALUE
  return gap < 0 ? `over by ${-gap}` : String(gap)
}

/** The designation, with the department that bounds it when the plan names one. */
export function positionLabel(row: PlanRow): { title: string; scope: string } {
  return {
    title: row.designation || NO_VALUE,
    scope: row.department || 'All departments',
  }
}

/** The basis stated beside the table: which plans are in force today and their windows. */
export function planBasis(plans: readonly PlanWindow[] | undefined): string {
  const list = plans ?? []
  if (!list.length) return ''
  const one = (p: PlanWindow) => `${p.name} (${formatDate(p.from_date)} to ${formatDate(p.to_date)})`
  return `${list.length === 1 ? 'Staffing plan' : 'Staffing plans'} in force today: ${list.map(one).join('; ')}. Gap is approved positions less active employees with the same designation and department.`
}

/** The rows to show; none when no plan is in force, so an empty table is never drawn as a healthy zero. */
export function planRows(plan: WorkforcePlan | null | undefined): PlanRow[] {
  return plan?.available ? (plan.rows ?? []) : []
}
