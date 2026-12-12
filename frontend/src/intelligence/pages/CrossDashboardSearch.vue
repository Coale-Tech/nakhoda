<template>
  <IntelligenceDashboardShell
    title="Search dashboards"
    subtitle="Find metrics, alerts and trends by keyword"
    :has-data="true"
    subject="search"
  >
    <div class="space-y-5 px-4 py-4 md:px-6 md:py-5">

      <div class="space-y-4">
        <div class="relative">
          <div
            class="relative flex items-center bg-surface-white border rounded-lg"
            :class="searchFocused ? 'border-outline-gray-3 ring-1 ring-outline-gray-3' : 'border-outline-gray-2'"
          >
            <Search class="absolute left-3 w-5 h-5 text-ink-gray-5" aria-hidden="true" />
            <input
              ref="searchInput"
              v-model="searchQuery"
              type="text"
              placeholder="Search across all dashboards, e.g. budget variance alerts, employee metrics, sales trends"
              class="flex-1 pl-10 pr-32 py-3 border-0 rounded-lg bg-transparent text-ink-gray-8 placeholder-ink-gray-5 text-sm sm:text-base"
              @focus="searchFocused = true"
              @blur="handleSearchBlur"
              @input="handleSearchInput"
              @keydown.enter="performSearch"
              @keydown.down="navigateSuggestions(1)"
              @keydown.up="navigateSuggestions(-1)"
              @keydown.escape="clearSuggestions"
            />
            <div class="absolute right-2 flex items-center space-x-2">
              <Button v-if="searchQuery" variant="ghost" size="sm" :icon="X" label="Clear search" @click="clearSearch" />
              <Button variant="solid" size="sm" :loading="isSearching" @click="performSearch">Search</Button>
            </div>
          </div>

          <div
            v-show="showSuggestions && suggestions.length > 0"
            class="absolute top-full mt-1 w-full bg-surface-white border border-outline-gray-1 rounded-lg z-50 max-h-64 overflow-y-auto"
          >
            <div
              v-for="(suggestion, index) in suggestions"
              :key="index"
              role="option"
              :aria-selected="activeSuggestionIndex === index"
              tabindex="0"
              class="px-4 py-3 cursor-pointer transition-colors duration-150 motion-reduce:transition-none"
              :class="activeSuggestionIndex === index ? 'bg-surface-gray-2' : 'hover:bg-surface-gray-1'"
              @click="selectSuggestion(suggestion)"
              @mouseenter="activeSuggestionIndex = index"
              @keydown.enter="selectSuggestion(suggestion)"
              @keydown.space.prevent="selectSuggestion(suggestion)"
            >
              <div class="flex items-center justify-between">
                <span class="text-ink-gray-8 text-sm">{{ suggestion.text }}</span>
                <span class="text-sm text-ink-gray-7">{{ getSuggestionLabel(suggestion.type) }}</span>
              </div>
            </div>
          </div>
        </div>

        <div v-show="showAdvancedFilters" class="bg-surface-gray-1 rounded-lg p-4 space-y-4">
          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div class="space-y-1">
              <label class="text-sm font-medium text-ink-gray-7" for="filter-dashboard">Dashboard</label>
              <Select id="filter-dashboard" v-model="searchFilters.dashboard" :options="dashboardOptions" class="text-sm" />
            </div>
            <div class="space-y-1">
              <label class="text-sm font-medium text-ink-gray-7" for="filter-time">Time period</label>
              <Select id="filter-time" v-model="searchFilters.time_period" :options="timePeriodOptions" class="text-sm" />
            </div>
            <div class="space-y-1">
              <label class="text-sm font-medium text-ink-gray-7" for="filter-category">Category</label>
              <Select id="filter-category" v-model="searchFilters.category" :options="categoryOptions" class="text-sm" />
            </div>
            <div class="space-y-1">
              <label class="text-sm font-medium text-ink-gray-7" for="filter-priority">Priority</label>
              <Select id="filter-priority" v-model="searchFilters.priority" :options="priorityOptions" class="text-sm" />
            </div>
          </div>
          <div class="flex items-center justify-end gap-2">
            <Button variant="ghost" size="sm" @click="clearFilters">Clear filters</Button>
            <Button variant="solid" theme="gray" size="sm" @click="applyFilters">Apply filters</Button>
          </div>
        </div>

        <div class="flex items-center flex-wrap gap-2">
          <Button variant="ghost" size="sm" @click="toggleAdvancedFilters">
            <template #prefix><Filter class="w-4 h-4" /></template>
            {{ showAdvancedFilters ? 'Hide' : 'Show' }} filters
          </Button>
          <Button variant="ghost" size="sm" @click="showSearchHistory = !showSearchHistory">
            <template #prefix><Clock class="w-4 h-4" /></template>
            Search history
          </Button>
          <Button variant="ghost" size="sm" @click="showSearchHelp = true">
            <template #prefix><HelpCircle class="w-4 h-4" /></template>
            Help
          </Button>
        </div>
      </div>

      <div v-if="hasSearched" class="space-y-6">

        <div v-if="isSearching" class="space-y-3">
          <SkeletonBlock class="h-6 w-48 rounded" />
          <SkeletonBlock class="h-24 w-full rounded-lg" />
          <SkeletonBlock class="h-24 w-full rounded-lg" />
          <SkeletonBlock class="h-24 w-full rounded-lg" />
        </div>

        <div v-else-if="searchError" class="rounded-lg border border-outline-gray-1 bg-surface-white p-4 space-y-3">
          <p class="text-sm text-ink-gray-7">{{ searchError }}</p>
          <Button variant="subtle" size="sm" @click="performSearch">Try again</Button>
        </div>

        <template v-else>
          <div class="flex items-center justify-between">
            <div>
              <h2 class="text-xl font-semibold text-ink-gray-9">
                Search results
                <span v-if="searchResults?.total_results" class="text-base font-normal text-ink-gray-6">
                  ({{ searchResults.total_results }} found)
                </span>
              </h2>
              <p v-if="lastSearchQuery" class="text-sm text-ink-gray-7">Results for: "{{ lastSearchQuery }}"</p>
            </div>
            <Button variant="ghost" size="sm" @click="exportSearchResults">
              <template #prefix><Download class="w-4 h-4" /></template>
              Export
            </Button>
          </div>

          <div v-if="searchResults?.summary" class="space-y-4 rounded-lg border border-outline-gray-1 bg-surface-white p-4">
            <div class="flex flex-wrap items-center gap-x-6 gap-y-3">
              <div class="flex flex-col">
                <span class="tnum text-lg font-semibold text-ink-gray-9">{{ searchResults.summary.domains_searched }}</span>
                <span class="text-sm text-ink-gray-7">Dashboards searched</span>
              </div>
              <div class="flex flex-col">
                <span class="tnum text-lg font-semibold text-ink-gray-9">{{ searchResults.summary.categories_found }}</span>
                <span class="text-sm text-ink-gray-7">Categories found</span>
              </div>
            </div>
            <div v-if="agentResponse" class="flex flex-col gap-1">
              <span class="text-sm font-medium text-ink-gray-7">Search assistant</span>
              <p class="text-ink-gray-7 text-sm leading-relaxed">{{ agentResponse }}</p>
            </div>
            <p class="text-xs text-ink-gray-7">
              <template v-if="searchResults.search_time">Retrieved {{ formatDateTime(searchResults.search_time) }}. </template>
              Match is the share of your search words found in the record: 100% when all appear as whole words, partial words count half. Relevant is how closely your words match a dashboard's topic keywords.
            </p>
          </div>

          <div v-if="searchResults?.total_results === 0" class="text-center py-12">
            <div class="space-y-6">
              <p class="text-lg font-semibold text-ink-gray-9">No results found</p>
              <p class="text-ink-gray-6">We couldn't find any results matching your search criteria.</p>
              <div v-if="searchResults?.suggestions?.length" class="space-y-3">
                <p class="text-sm font-medium text-ink-gray-7">Try these suggestions:</p>
                <div class="flex flex-wrap gap-2 justify-center">
                  <Button
                    v-for="suggestion in searchResults.suggestions"
                    :key="suggestion"
                    variant="ghost"
                    size="sm"
                    @click="searchQuery = suggestion; performSearch()"
                  >{{ suggestion }}</Button>
                </div>
              </div>
              <div v-if="navigationRecommendations" class="space-y-3 text-left max-w-sm mx-auto">
                <p class="text-sm font-medium text-ink-gray-7">{{ navigationRecommendations.message }}</p>
                <div class="space-y-2">
                  <div
                    v-for="rec in navigationRecommendations.suggestions"
                    :key="rec.dashboard_name"
                    class="rounded-lg border border-outline-gray-1 bg-surface-white p-3 hover:bg-surface-gray-1 cursor-pointer transition-colors duration-150 motion-reduce:transition-none"
                    @click="navigateToDashboard(rec.url)"
                  >
                    <div class="flex items-center gap-3">
                      <ArrowRight class="w-4 h-4 text-ink-gray-6 flex-shrink-0" aria-hidden="true" />
                      <div class="flex flex-col">
                        <span class="text-sm font-medium text-ink-gray-9">{{ rec.dashboard_name }}</span>
                        <span class="text-xs text-ink-gray-6">{{ rec.reason }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="space-y-4">
            <Tabs v-model="activeResultViewIndex" :tabs="resultTabItems" />
            <div class="space-y-3">
              <div
                v-for="result in filteredResults"
                :key="result.id"
                role="button"
                tabindex="0"
                class="cursor-pointer"
                @click="navigateToResult(result)"
                @keydown.enter="navigateToResult(result)"
              >
                <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-4 hover:bg-surface-gray-1">
                  <div class="space-y-3">
                    <div class="flex items-start justify-between gap-3">
                      <div class="flex-1 min-w-0 space-y-2">
                        <h3 class="text-base font-medium text-ink-gray-9 leading-tight">{{ result.title }}</h3>
                        <div class="flex items-center flex-wrap gap-2">
                          <StatusDot v-if="result.category === 'alerts'" severity="high" :label="getCategoryLabel(result.category)" class="text-sm" />
                          <span v-else class="text-sm text-ink-gray-7">{{ getCategoryLabel(result.category) }}</span>
                          <span class="text-sm text-ink-gray-7">{{ getDomainLabel(result.metadata?.domain || '') }}</span>
                          <span class="tnum text-sm text-ink-gray-7">{{ Math.round((result.relevance_score || 0) * 100) }}% match</span>
                        </div>
                      </div>
                      <div class="flex items-center gap-1 flex-shrink-0">
                        <Button variant="ghost" size="sm" :icon="Star" label="Save to favorites" @click.stop="saveToFavorites(result)" />
                        <Button variant="ghost" size="sm" :icon="ArrowRight" label="Go to result" @click="navigateToResult(result)" />
                      </div>
                    </div>
                    <p class="text-ink-gray-6 text-sm leading-relaxed">{{ result.preview }}</p>
                    <div class="flex items-center justify-between text-xs text-ink-gray-6">
                      <div class="flex items-center gap-1">
                        <span class="truncate max-w-xs">{{ result.source_path }}</span>
                      </div>
                      <div v-if="result.metadata?.last_updated" class="flex items-center gap-1">
                        <span>Updated {{ formatDateTime(result.metadata.last_updated) }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>

      <div v-if="navigationSuggestions?.related_dashboards?.length" class="space-y-4">
        <SectionHeader variant="caption" title="Explore related dashboards" :level="2" />
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div
            v-for="dashboard in navigationSuggestions.related_dashboards"
            :key="dashboard.id"
            role="button"
            tabindex="0"
            class="rounded-lg border border-outline-gray-1 bg-surface-white p-4 hover:bg-surface-gray-1 cursor-pointer"
            @click="navigateToDashboard(dashboard.url, dashboard.id)"
            @keydown.enter="navigateToDashboard(dashboard.url, dashboard.id)"
          >
            <div class="space-y-3">
              <div class="flex items-center gap-2">
                <span class="text-sm font-medium text-ink-gray-9">{{ dashboard.name }}</span>
              </div>
              <div class="space-y-1">
                <div
                  class="w-full h-1.5 bg-surface-gray-2 rounded-full overflow-hidden"
                  role="img"
                  :aria-label="`${dashboard.name}: ${Math.round(dashboard.relevance * 100)}% relevant`"
                >
                  <div
                    class="h-full bg-surface-gray-4"
                    :style="{ width: `${dashboard.relevance * 100}%` }"
                  ></div>
                </div>
                <span class="text-xs text-ink-gray-6">{{ Math.round(dashboard.relevance * 100) }}% relevant</span>
              </div>
            </div>
          </div>
        </div>
      </div>

    </div>

    <div
      v-show="showSearchHistory"
      class="fixed right-0 top-0 h-full w-full bg-surface-white border-l border-outline-gray-1 z-50 p-4 overflow-y-auto sm:w-80"
    >
      <div class="rounded-lg border border-outline-gray-1 bg-surface-white p-4">
        <div class="flex items-center justify-between mb-4">
          <p class="flex items-center gap-2 text-base font-semibold text-ink-gray-9">
            Search history
          </p>
          <Button variant="ghost" size="sm" :icon="X" label="Close search history" @click="showSearchHistory = false" />
        </div>
        <div class="space-y-2">
          <div
            v-for="item in searchHistory"
            :key="item.timestamp"
            role="button"
            tabindex="0"
            class="p-3 bg-surface-gray-1 rounded-lg cursor-pointer hover:bg-surface-gray-2 transition-colors duration-150 motion-reduce:transition-none"
            @click="searchQuery = item.query; performSearch()"
            @keydown.enter="searchQuery = item.query; performSearch()"
          >
            <div class="text-sm font-medium text-ink-gray-9">{{ item.query }}</div>
            <div class="flex items-center justify-between text-xs text-ink-gray-6 mt-1">
              <span>{{ item.results_count }} results</span>
              <span>{{ formatDateTime(item.timestamp) }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <Dialog v-model="showSearchHelp" title="Search help">
      <template #default>
        <div class="space-y-6">
          <div v-if="searchHelpContent" class="space-y-6">
            <div class="space-y-3">
              <p class="text-sm font-semibold text-ink-gray-9">What I can do</p>
              <ul class="space-y-2 text-sm text-ink-gray-6 list-disc list-inside">
                <li v-for="capability in searchHelpContent.capabilities" :key="capability">{{ capability }}</li>
              </ul>
            </div>
            <div class="space-y-3">
              <p class="text-sm font-semibold text-ink-gray-9">Sample queries</p>
              <div class="flex flex-wrap gap-2">
                <Button
                  v-for="query in searchHelpContent.sample_queries"
                  :key="query"
                  variant="ghost"
                  size="sm"
                  @click="searchQuery = query; showSearchHelp = false; performSearch()"
                >{{ query }}</Button>
              </div>
            </div>
            <div class="space-y-3">
              <p class="text-sm font-semibold text-ink-gray-9">Search tips</p>
              <ul class="space-y-2 text-sm text-ink-gray-6 list-disc list-inside">
                <li v-for="tip in searchHelpContent.tips" :key="tip">{{ tip }}</li>
              </ul>
            </div>
          </div>
        </div>
      </template>
    </Dialog>
  </IntelligenceDashboardShell>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import {
  Search,
  X,
  Filter,
  Clock,
  HelpCircle,
  Download,
  ArrowRight,
  Star,
  BarChart3,
  TrendingUp,
  PieChart,
  Users,
  DollarSign,
  Factory,
  Heart,
  Leaf,
  Building,
  AlertCircle,
  Lightbulb,
  FileText
} from 'lucide-vue-next'
import { Button, Dialog, Select, Tabs } from 'frappe-ui'
import { apiCall } from '../helpers/api'
import { SEARCH_DASHBOARD_OPTIONS } from '../helpers/dashboards'
import { formatDateTime } from '../utils/format'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'

const router = useRouter()

const searchQuery = ref('')
const lastSearchQuery = ref('')
const searchFocused = ref(false)
const isSearching = ref(false)
const hasSearched = ref(false)
const searchError = ref('')
const showSuggestions = ref(false)
const showAdvancedFilters = ref(false)
const showSearchHistory = ref(false)
const showSearchHelp = ref(false)
const activeSuggestionIndex = ref(-1)

const searchResults = ref(null)
const suggestions = ref([])
const searchHistory = ref([])
const agentResponse = ref('')
const navigationRecommendations = ref(null)
const navigationSuggestions = ref(null)
const searchHelpContent = ref(null)

const searchFilters = ref({
  dashboard: '',
  time_period: '',
  category: '',
  priority: ''
})

// From `helpers/dashboards`. The previous hand-written list had eight entries
// for ten dashboards: Tax, Procurement, Inventory, Marketing and Risk were
// absent (unfilterable), while `budget`, `sales` and `customer` were ghosts left
// behind by two dashboard merges.
const availableDashboards = ref(SEARCH_DASHBOARD_OPTIONS)

/**
 * Search-result categories: display label and icon name per tab.
 *
 * Expressed as JSDoc, not a TS interface, because this component's
 * `<script setup>` has no `lang="ts"`. Converting the file surfaces 631
 * pre-existing type errors across its 1350 lines, which is its own task.
 *
 * @type {import('vue').Ref<Record<string, { label: string, icon: string }>>}
 */
const resultCategories = ref({
  metrics: { label: 'Key metrics', icon: 'trending-up' },
  alerts: { label: 'Alerts and issues', icon: 'alert-circle' },
  recommendations: { label: 'Recommendations', icon: 'lightbulb' },
  trends: { label: 'Trends', icon: 'bar-chart' },
  summary: { label: 'Summaries', icon: 'file-text' },
  departmental: { label: 'Departments', icon: 'building' }
})

// Result category tabs: 'all' + one per category key, in order.
const RESULT_VIEW_IDS = ['all', 'metrics', 'alerts', 'recommendations', 'trends', 'summary', 'departmental']
const activeResultViewIndex = ref(0)
const activeResultView = computed(() => RESULT_VIEW_IDS[activeResultViewIndex.value] ?? 'all')
const resultTabItems = computed(() =>
  ['All results', ...Object.values(resultCategories.value).map((c) => c.label)].map((label, value) => ({ label, value })),
)

const dashboardOptions = computed(() => [
  { value: '', label: 'All dashboards' },
  ...availableDashboards.value.map(d => ({ value: d.id, label: d.name })),
])
const timePeriodOptions = [
  { value: '', label: 'All time' },
  { value: 'today', label: 'Today' },
  { value: 'this_week', label: 'This week' },
  { value: 'this_month', label: 'This month' },
  { value: 'this_quarter', label: 'This quarter' },
  { value: 'this_year', label: 'This year' },
]
const categoryOptions = [
  { value: '', label: 'All categories' },
  { value: 'metrics', label: 'Key metrics' },
  { value: 'alerts', label: 'Alerts and issues' },
  { value: 'recommendations', label: 'Recommendations' },
  { value: 'trends', label: 'Trends' },
  { value: 'summary', label: 'Summaries' },
  { value: 'departmental', label: 'Departments' },
]
const priorityOptions = [
  { value: '', label: 'All priorities' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
]

let suggestionTimer = null

const filteredResults = computed(() => {
  if (!searchResults.value?.results?.top_results) return []
  
  if (activeResultView.value === 'all') {
    return searchResults.value.results.top_results
  }
  
  return searchResults.value.results.by_category?.[activeResultView.value] || []
})

const hasMoreResults = computed(() => {
  const currentResults = filteredResults.value?.length || 0
  const totalResults = searchResults.value?.total_results || 0
  return currentResults < totalResults && currentResults >= 20
})

const handleSearchInput = () => {
  clearTimeout(suggestionTimer)
  
  if (searchQuery.value.length >= 2) {
    suggestionTimer = setTimeout(() => {
      fetchSuggestions()
    }, 300)
  } else {
    clearSuggestions()
  }
}

const handleSearchBlur = () => {
  // Delay hiding suggestions to allow clicks
  setTimeout(() => {
    searchFocused.value = false
    showSuggestions.value = false
  }, 150)
}

const clearSearch = () => {
  searchQuery.value = ''
  clearSuggestions()
}

const clearSuggestions = () => {
  showSuggestions.value = false
  suggestions.value = []
  activeSuggestionIndex.value = -1
}

const navigateSuggestions = (direction) => {
  if (!showSuggestions.value || suggestions.value.length === 0) return
  
  activeSuggestionIndex.value += direction
  
  if (activeSuggestionIndex.value < 0) {
    activeSuggestionIndex.value = suggestions.value.length - 1
  } else if (activeSuggestionIndex.value >= suggestions.value.length) {
    activeSuggestionIndex.value = 0
  }
}

const selectSuggestion = (suggestion) => {
  searchQuery.value = suggestion.text
  clearSuggestions()
  performSearch()
}

const fetchSuggestions = async () => {
  try {
    const result = await apiCall('nakhoda.api.intelligence.search.get_search_suggestions', {
      partial_query: searchQuery.value,
      context: JSON.stringify({
        dashboard: 'cross_dashboard_search'
      })
    })

    suggestions.value = result
    showSuggestions.value = true
  } catch (error) {
    console.error('Error fetching suggestions:', error)
  }
}

const performSearch = async () => {
  if (!searchQuery.value.trim()) return

  isSearching.value = true
  hasSearched.value = true
  searchError.value = ''
  searchResults.value = null
  lastSearchQuery.value = searchQuery.value
  clearSuggestions()

  try {
    const response = await apiCall('nakhoda.api.intelligence.search.perform_cross_dashboard_search', {
      query: searchQuery.value,
      filters: searchFilters.value,
      context: {
        current_dashboard: 'cross_dashboard_search',
        user_preferences: {}
      }
    })

    // perform_cross_dashboard_search puts total_results/summary at the
    // response top level (see api/ml/search.py docstring), not inside
    // search_results -- merge them in so the template's
    // searchResults.total_results / searchResults.summary reads (results
    // count badge, summary card, and the total_results === 0 "no results"
    // branch) see the real numbers instead of always-undefined.
    searchResults.value = {
      ...response.search_results,
      total_results: response.total_results,
      summary: response.summary,
      search_time: response.search_time,
    }
    agentResponse.value = response.agent_response || ''
    navigationSuggestions.value = response.search_results?.navigation
    navigationRecommendations.value = response.navigation_recommendations
  } catch (err) {
    searchError.value = (err instanceof Error ? err.message : null) || 'Search failed. Please try again.'
  } finally {
    isSearching.value = false
  }
}

const toggleAdvancedFilters = () => {
  showAdvancedFilters.value = !showAdvancedFilters.value
}

const clearFilters = () => {
  searchFilters.value = {
    dashboard: '',
    time_period: '',
    category: '',
    priority: ''
  }
}

const applyFilters = () => {
  if (hasSearched.value) {
    performSearch()
  }
}

const navigateToResult = (result) => {
  if (result.navigation_url) {
    router.push(result.navigation_url)
  }
}

const navigateToDashboard = (url, dashboardId = '') => {
  router.push(url + (searchQuery.value ? `?search=${encodeURIComponent(searchQuery.value)}` : ''))
}

const saveToFavorites = async (result) => {
  try {
    await apiCall('nakhoda.api.intelligence.search.save_search_favorite', {
      query: lastSearchQuery.value,
      title: result.title
    })
  } catch (error) {
    console.error('Error saving favorite:', error)
  }
}

const exportSearchResults = () => {
  const data = {
    query: lastSearchQuery.value,
    results: filteredResults.value,
    timestamp: new Date().toISOString()
  }
  
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `search-results-${Date.now()}.json`
  a.click()
  URL.revokeObjectURL(url)
}

const loadSearchHistory = async () => {
  try {
    searchHistory.value = await apiCall('nakhoda.api.intelligence.search.get_search_history')
  } catch (error) {
    console.error('Error loading search history:', error)
  }
}

const loadSearchHelp = async () => {
  try {
    const result = await apiCall('nakhoda.api.intelligence.search.get_search_help')
    searchHelpContent.value = result.help_content
  } catch (error) {
    console.error('Error loading search help:', error)
  }
}

const getSuggestionVariant = (type) => {
  const variants = {
    query_completion: 'solid',
    context_suggestion: 'outline',
    popular_search: 'subtle'
  }
  return variants[type] || 'outline'
}

const getSuggestionLabel = (type) => {
  const labels = {
    query_completion: 'Complete',
    context_suggestion: 'Suggested',
    popular_search: 'Popular'
  }
  return labels[type] || 'Suggestion'
}

const getCategoryCount = (categoryId) => {
  return searchResults.value?.results?.by_category?.[categoryId]?.length || 0
}

const getCategoryIcon = (iconName) => {
  const icons = {
    'trending-up': TrendingUp,
    'alert-circle': AlertCircle,
    'lightbulb': Lightbulb,
    'bar-chart': BarChart3,
    'file-text': FileText,
    'building': Building
  }
  return icons[iconName] || TrendingUp
}

const getCategoryVariant = (category) => {
  const variants = {
    alerts: 'solid',
    recommendations: 'solid',
    metrics: 'outline',
    trends: 'outline',
    summary: 'subtle',
    departmental: 'subtle'
  }
  return variants[category] || 'outline'
}

const getCategoryLabel = (category) => {
  return resultCategories.value[category]?.label || category
}

const getDomainLabel = (domainId) => {
  const domain = availableDashboards.value.find(d => d.id === domainId)
  return domain?.name || domainId
}

const searchInput = ref(null)

onMounted(() => {
  loadSearchHistory()
  loadSearchHelp()
  
  nextTick(() => {
    if (searchInput.value) {
      searchInput.value.focus()
    }
  })
})

onUnmounted(() => { clearTimeout(suggestionTimer) })

watch(() => router.currentRoute.value.query.search, (newSearch) => {
  if (newSearch && newSearch !== searchQuery.value) {
    searchQuery.value = newSearch
    performSearch()
  }
})
</script>