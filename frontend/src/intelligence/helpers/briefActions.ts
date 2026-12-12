import type { Brief } from '../components/TabBrief.vue'
import type { AttentionItem } from '../components/AttentionList.vue'

/** Server sentences embed item group names, which carry a stray space before a comma. */
const tidyText = (s: string) => s.replace(/\s+,/g, ',')

/**
 * A tab brief's server-ranked actions as AttentionList rows, so a secondary tab
 * shows banner, strip, one list, not a second numbered "Actions" card.
 * The action title is the row text; its explanation and impact are the stake.
 */
export function briefActionItems(brief?: Brief | null, max = 3): AttentionItem[] {
  return (brief?.actions ?? []).slice(0, max).map((a) => ({
    severity: brief?.severity,
    text: tidyText(a.title),
    consequence: tidyText([a.text, a.impact].filter(Boolean).join(' · ')) || undefined,
  }))
}

/** The banner is the headline; its detail lines restate the strip and tables below it. */
export const headlineOnly = <T extends Brief | null | undefined>(brief: T): T =>
  (brief ? { ...brief, headline: tidyText(brief.headline), details: undefined } : brief) as T

export const headlineOnlyBriefs = (briefs?: Record<string, Brief> | null): Record<string, Brief> =>
  Object.fromEntries(Object.entries(briefs ?? {}).map(([k, b]) => [k, headlineOnly(b)]))
