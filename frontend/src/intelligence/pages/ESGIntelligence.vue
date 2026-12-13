<script setup lang="ts">
defineOptions({ name: 'ESGIntelligence' })
import { computed } from 'vue'
import { Leaf } from 'lucide-vue-next'
import { useRoute } from 'vue-router'
import RefreshButton from '../components/RefreshButton.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import { dashboardTitle } from '../helpers/dashboards'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import type { Brief } from '../components/TabBrief.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'

const route = useRoute()

// The backend answers `not_implemented` for every call (see esg.py), so this page is the empty state only.
// No `useDrillDown`, deliberately: there are no figures to drill into until a real ESG backend exists.
const {
  loading,
  refreshing,
  error,
  isPermissionError,
  warming,
  notImplemented,
  notImplementedMessage,
  hasData,
  reload,
  retry,
} = useIntelligenceDashboard<Record<string, never>>({
  url: 'nakhoda.api.intelligence.esg.get_esg_overview',
  cache: 'esg-intelligence',
})

/** Why there is nothing to show, from the composable's flags; the shell already draws the error and warming states above this. */
const emptyCause = computed(() =>
  isPermissionError.value
    ? 'You do not have permission to read ESG data. Ask an administrator for Sustainability read access.'
    : error.value
      ? 'ESG data could not be loaded. Try again.'
      : warming.value
        ? 'ESG data is still being computed. Check back shortly.'
        : 'The server returned no ESG data for this site.',
)

/** The empty-state verdict: the backend's own words, never a score. */
const unavailableBrief = computed<Brief>(() => ({
  severity: 'none',
  headline: 'ESG scoring is not connected to source records yet',
  details: [{ label: 'Status', text: notImplementedMessage.value || 'ESG intelligence is not yet backed by real data.' }],
}))
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      unit="All sites"
      measure="ESG scoring, not connected to source records"
      period="Current state, no period series"
      :loading="loading"
      :refreshing="refreshing"
      :error="error"
      :is-permission-error="isPermissionError"
      :warming="warming"
      :has-data="hasData"
      subject="ESG data"
      permission-hint="Ask an administrator for Sustainability read access."
      :kpi-count="0"
      @retry="retry"
    >
      <template #actions>
        <RefreshButton :loading="refreshing" @click="reload()" />
      </template>

      <template #empty>
        <div v-if="notImplemented" class="w-full min-w-0 self-start pb-16 md:pb-24 md:pr-16">
          <OverviewTemplate :brief="unavailableBrief" empty>
            <template #empty>
              <OverviewEmptyState
                :icon="Leaf"
                title="No ESG score to show yet"
                text="A score would have to be invented, so none is shown. The page stays empty until the scoring engine reads real records from this site."
                :steps="[
                  'Carbon, energy and waste',
                  'Workforce safety and diversity',
                  'Ethics and audit coverage',
                ]"
                :action="{ label: 'See supplier spend on Procurement', to: '/procurement-intelligence' }"
              />
            </template>
          </OverviewTemplate>
        </div>
        <p v-else class="text-sm text-ink-gray-7">{{ emptyCause }}</p>
      </template>
    </IntelligenceDashboardShell>
  </div>
</template>
