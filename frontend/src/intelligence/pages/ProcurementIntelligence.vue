<template>
  <div class="flex min-h-0 flex-1 flex-col">
    <IntelligenceDashboardShell
      :title="dashboardTitle(route.name)"
      :unit="unitLabel"
      :measure="measureLabel"
      :period="periodLabel"
      :updated-at="lastUpdated ?? undefined"
      :loading="loading"
      :refreshing="refreshing"
      :error="error ?? undefined"
      :is-permission-error="isPermissionError"
      :has-data="hasData"
      :warming="warming"
      :not-implemented="notImplemented"
      :not-implemented-message="notImplementedMessage"
      :kpi-count="5"
      subject="procurement data"
      permission-hint="Ask an administrator for procurement read access."
      @retry="retry"
    >
      <template #actions>
        <IntelligenceDateFilter v-model="dateFilter" />
        <RefreshButton :loading="refreshing" @click="reload" />
      </template>

      <div class="flex min-w-0 flex-col gap-6 p-4 md:p-6">
        <Tabs v-model="tabIndex" :tabs="tabDefs" />

        <!-- Tab 1: Spend overview -->
        <OverviewTemplate
          v-if="activeTab === 'spend'"
          :brief="spendBrief"
          :as-of="lastUpdated ?? undefined"
          :kpis="spendStrip"
          :currency="baseCurrency"
          :chart-title="`Monthly spend, complete months`"
          :chart-hint="`Spend${inCur}`"
          :exceptions="attentionItems"
          :empty="!spendBrief"
          :sources="SOURCES"
          :footnote="FOOTNOTE"
          :retrieved="retrieved"
        >
          <template #empty>
            <OverviewEmptyState
              title="No purchase invoices in this period"
              text="Spend, suppliers and delivery appear here once purchase invoices are posted. Try a longer date range."
              :steps="['Monthly spend', 'Top suppliers', 'Spend by category', 'On-time delivery']"
            />
          </template>

          <template #chart>
            <IntelligenceChart
              v-if="completeTrendData.length"
              class="h-72"
              :config="monthlySpendConfig"
              :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })"
            />
            <div v-else class="flex h-48 items-center justify-center text-sm text-ink-gray-7">
              No spend data available
            </div>
            <p v-if="spendTrendNote && !completeTrendData.length" class="text-sm text-ink-gray-7">{{ spendTrendNote }}</p>
            <table v-if="completeTrendData.length" class="sr-only">
              <caption>Monthly procurement spend (complete months)</caption>
              <thead>
                <tr>
                  <th scope="col">Month</th>
                  <th scope="col">Spend</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in completeTrendData" :key="row.period">
                  <th scope="row">{{ row.period }}</th>
                  <td>{{ formatCurrency(row.Spend) }}</td>
                </tr>
              </tbody>
            </table>
          </template>

          <template #panels>
            <!-- Top suppliers by spend (ranked bar list) -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader
                variant="caption"
                title="Top suppliers by spend, with running total"
                :hint="`${topSuppliersCount}Share of period spend, bars on a 0-100% scale, amount${inCur}. Select a row to view invoices`"
                :level="3"
              />
              <div v-if="topSupplierRows.length" class="mt-4 space-y-0.5">
                <div class="flex items-center gap-3 px-1 text-sm text-ink-gray-7">
                  <span class="w-5 shrink-0"></span>
                  <span class="min-w-0 flex-1">Supplier</span>
                  <span class="w-16 shrink-0 sm:w-24" aria-hidden="true"></span>
                  <span class="w-12 shrink-0 text-right">Share</span>
                  <span class="w-12 shrink-0 text-right">Running</span>
                  <span class="w-20 shrink-0 text-right">Amount</span>
                </div>
                <div
                  v-for="(sup, idx) in topSupplierRows"
                  :key="sup.supplier"
                  class="flex cursor-pointer items-center gap-3 rounded px-1 py-2 transition-colors hover:bg-surface-gray-1 motion-reduce:transition-none"
                  role="button"
                  tabindex="0"
                  :aria-label="`View ${supplierLabel(sup)} invoices`"
                  @click="openSupplierInvoices(sup)"
                  @keydown.enter.prevent="openSupplierInvoices(sup)"
                  @keydown.space.prevent="openSupplierInvoices(sup)"
                >
                  <span class="tnum w-5 shrink-0 text-right text-sm font-medium text-ink-gray-9">{{ idx + 1 }}</span>
                  <span class="min-w-0 flex-1 truncate text-sm text-ink-gray-9">{{ supplierLabel(sup) }}</span>
                  <!-- bar is decorative: the percentage carries the value -->
                  <div class="h-1.5 w-16 shrink-0 rounded-full bg-surface-gray-2 sm:w-24" aria-hidden="true">
                    <div v-if="sup.pct_of_total != null" class="h-full rounded-full bg-accent" :style="{ width: `${sup.width}%` }"></div>
                  </div>
                  <span class="tnum w-12 shrink-0 text-right text-sm text-ink-gray-7">{{ formatPercent(sup.pct_of_total) }}</span>
                  <span class="tnum w-12 shrink-0 text-right text-sm text-ink-gray-7">{{ formatPercent(sup.cum) }}</span>
                  <span class="tnum w-20 shrink-0 text-right text-sm font-medium text-ink-gray-9">
                    {{ formatCurrency(sup.spend) }}
                  </span>
                </div>
              </div>
              <div v-else class="py-6 text-center text-sm text-ink-gray-7">No suppliers found</div>
            </div>

            <!-- Spend by category (ranked bar list) -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Spend by item category" :hint="`${categoriesCount}Share of item spend, bars on a 0-100% scale, amount${inCur}`" :level="3" />
              <div v-if="categoryRows.length" class="mt-4 space-y-0.5">
                <div class="flex items-center gap-3 px-1 text-sm text-ink-gray-7">
                  <span class="min-w-0 flex-1">Category</span>
                  <span class="w-16 shrink-0 sm:w-24" aria-hidden="true"></span>
                  <span class="w-12 shrink-0 text-right">Share</span>
                  <span class="w-20 shrink-0 text-right">Amount</span>
                </div>
                <div v-for="c in categoryRows" :key="c.category" class="flex items-center gap-3 px-1 py-2">
                  <span class="min-w-0 flex-1 truncate text-sm text-ink-gray-9">{{ groupLabel(c.category) }}</span>
                  <div class="h-1.5 w-16 shrink-0 rounded-full bg-surface-gray-2 sm:w-24" aria-hidden="true">
                    <div v-if="c.pct_of_total != null" class="h-full rounded-full bg-accent" :style="{ width: `${c.width}%` }"></div>
                  </div>
                  <span class="tnum w-12 shrink-0 text-right text-sm text-ink-gray-7">{{ formatPercent(c.pct_of_total) }}</span>
                  <span class="tnum w-20 shrink-0 text-right text-sm font-medium text-ink-gray-9">
                    {{ formatCurrency(c.spend) }}
                  </span>
                </div>
              </div>
              <div v-else class="py-6 text-center text-sm text-ink-gray-7">No categories found</div>
            </div>
          </template>
        </OverviewTemplate>

        <!-- Tab 2: Supplier performance -->
        <div v-if="activeTab === 'suppliers'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.suppliers" />
          <StatStrip :items="suppliersStrip" />
          <AttentionList v-if="briefActionItems(tabBriefs.suppliers).length" :items="briefActionItems(tabBriefs.suppliers)" title="Next steps" :level="2" />

          <!-- Supplier ranking: one sorted bar chart replaces the top and bottom card lists -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Supplier performance score, best first" hint="Score 0-100: on-time 40%, quality 30%, lead time 20%, PO volume 10%, with missing parts reweighted. Up to 15 scored suppliers, mark is the average score" :level="2" />
            <IntelligenceChart
              v-if="supplierScoreRows.length"
              class="mt-4"
              :style="{ height: `${Math.max(12, supplierScoreRows.length * 2.25)}rem` }"
              :config="supplierScoreConfig"
              :value-format="(v) => formatCount(v, { decimals: 1 })"
            />
            <div v-else class="py-6 text-center text-sm text-ink-gray-7">No supplier performance data</div>
          </div>

          <!-- All suppliers table -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Supplier scores and delivery detail" :hint="`PO amount${inCur}. On-time (default limits of this dashboard): marks at ${RATE_THRESHOLDS.warn}% and ${RATE_THRESHOLDS.good}%, ${RATE_THRESHOLDS.good}% and above is good, below ${RATE_THRESHOLDS.warn}% is poor. Select a supplier to see its purchase orders`" :level="2" />
            <div v-if="supplierData.all_suppliers?.length" class="mt-4 overflow-x-auto">
              <List aria-label="Supplier scores and delivery detail" class="tnum list-row-px-4 min-w-[760px]" :columns="['minmax(0,1.8fr)', 'minmax(0,0.8fr)', 'minmax(0,1.1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,0.9fr)', 'minmax(0,0.9fr)']">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell class="text-sm text-ink-gray-7">Supplier</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">POs</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">PO amount</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">On-time, %</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Quality, %</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Lead time, days</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Score, 0-100</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('suppliers', supplierData.all_suppliers?.slice(0, 20))" row-key="supplier" v-slot="{ item: sup }">
                  <ListRow class="py-3" @click="openSupplierPOs(sup)">
                    <ListCell>
                      <button type="button" :class="LINK_BUTTON_CLASS" class="min-w-0 truncate" @click.stop="openSupplierPOs(sup)">
                        {{ supplierLabel(sup) }}
                      </button>
                    </ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-7">{{ formatCount(sup.po_count) }}</ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-9">{{ formatCurrency(sup.total_value) }}</ListCell>
                    <ListCell class="justify-end gap-2 text-sm text-ink-gray-9">
                      <span v-if="Number.isFinite(sup.on_time_rate)" class="relative h-1.5 w-14 shrink-0 rounded-full bg-surface-gray-2" aria-hidden="true">
                        <span class="block h-full rounded-full bg-accent" :style="{ width: `${markPct(sup.on_time_rate as number, 100)}%` }"></span>
                        <span v-for="mark in [RATE_THRESHOLDS.warn, RATE_THRESHOLDS.good]" :key="mark" class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-7" :style="{ left: `${mark}%` }"></span>
                      </span>
                      <span class="w-14 text-right">{{ formatPercent(sup.on_time_rate) }}</span>
                    </ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-9">{{ formatPercent(sup.quality_rate) }}</ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-7">{{ formatCount(sup.avg_lead_time, { decimals: 1 }) }}</ListCell>
                    <ListCell class="justify-end text-sm font-medium text-ink-gray-9">{{ scoreLabel(sup.overall_score) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
              <ShowAllRow v-model="expanded.suppliers" :total="Math.min(20, supplierData.all_suppliers?.length ?? 0)" />
            </div>
            <div v-else class="py-6 text-center text-sm text-ink-gray-7">No supplier data available</div>
          </div>
        </div>

        <!-- Tab 3: Purchase analytics -->
        <div v-if="activeTab === 'analytics'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.analytics" />
          <StatStrip :items="analyticsStrip" />
          <AttentionList v-if="briefActionItems(tabBriefs.analytics).length" :items="briefActionItems(tabBriefs.analytics)" title="Next steps" :level="2" />

          <!-- Status table and monthly chart side by side -->
          <div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
          <!-- PO status summary -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Purchase orders by status" :hint="`POs ordered in period, amounts${inCur}`" :level="2">
              <template #actions>
                <div class="flex flex-wrap items-center gap-2">
                  <Button size="sm" variant="subtle" @click="drillDown.open(PROC_ENDPOINT, 'Total purchase orders', { metric: 'total_pos', date_filter: dateFilter })">View all POs</Button>
                  <Button size="sm" variant="subtle" @click="drillDown.open(PROC_ENDPOINT, 'Overdue purchase orders', { metric: 'overdue_pos' })">View overdue POs</Button>
                </div>
              </template>
            </SectionHeader>
            <div v-if="purchaseData.po_status_summary?.length" class="mt-4 overflow-x-auto">
              <List aria-label="Purchase orders by status" class="tnum list-row-px-4 min-w-[420px]" :columns="['minmax(0,1.6fr)', 'minmax(0,0.7fr)', 'minmax(0,1fr)']">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell class="text-sm text-ink-gray-7">Status</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">POs</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Amount</ListHeaderCell>
                </ListHeader>
                <ListRows :items="purchaseData.po_status_summary" row-key="status" v-slot="{ item: status }">
                  <ListRow class="py-3">
                    <ListCell class="text-sm text-ink-gray-9">{{ status.status }}</ListCell>
                    <ListCell class="justify-end text-sm font-medium text-ink-gray-9">{{ formatCount(status.count) }}</ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-7">{{ formatCurrency(status.value) }}</ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>
            <div v-else class="py-6 text-center text-sm text-ink-gray-7">No purchase order status data</div>
          </div>

          <!-- Monthly PO trend -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Monthly purchase order amount" :hint="`PO amount${inCur}, complete months`" :level="2" />
            <IntelligenceChart v-if="poTrend.rows.length" class="mt-4 h-48 sm:h-56 lg:h-64" :config="monthlyPOConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" />
            <div v-else class="flex h-48 items-center justify-center text-sm text-ink-gray-7">
              No purchase order data available
            </div>
            <p v-if="poTrendNote && !poTrend.rows.length" class="mt-3 text-sm text-ink-gray-7">{{ poTrendNote }}</p>
            <table v-if="poTrend.rows.length" class="sr-only">
              <caption>Monthly purchase order value</caption>
              <thead>
                <tr>
                  <th scope="col">Month</th>
                  <th scope="col">PO amount</th>
                  <th scope="col">PO count</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="month in poTrend.rows" :key="month.period">
                  <th scope="row">{{ monthLabel(month) }}</th>
                  <td>{{ formatCurrency(month.po_value) }}</td>
                  <td>{{ formatCount(month.po_count) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          </div>

          <!-- Pending POs -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" :title="`Pending purchase orders, ${formatCount(purchaseData.pending_count)} open`" :hint="`Current, amounts${inCur}. Pending days (default limits of this dashboard): marks at ${PENDING_MARKS.good} and ${PENDING_MARKS.warn} days, over ${PENDING_MARKS.warn} is late`" :level="2" />
            <div v-if="purchaseData.pending_pos?.length" class="mt-4 overflow-x-auto">
              <List aria-label="Pending purchase orders" class="tnum list-row-px-4 min-w-[820px]" :columns="['minmax(11.5rem,1.4fr)', 'minmax(0,1.4fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,0.9fr)']">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell class="text-sm text-ink-gray-7">PO</ListHeaderCell>
                  <ListHeaderCell class="text-sm text-ink-gray-7">Supplier</ListHeaderCell>
                  <ListHeaderCell class="text-sm text-ink-gray-7">Date</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Amount</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Pending, days</ListHeaderCell>
                  <ListHeaderCell class="text-sm text-ink-gray-7">Status</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('pendingPos', purchaseData.pending_pos?.slice(0, 15))" row-key="name" v-slot="{ item: po }">
                  <ListRow class="py-3">
                    <ListCell>
                      <button type="button" :class="LINK_BUTTON_CLASS" :aria-label="`Open purchase order ${po.name}`"
                              @click="openDocument('Purchase Order', po.name)">
                        {{ po.name }}
                      </button>
                    </ListCell>
                    <ListCell class="text-sm text-ink-gray-9"><span class="truncate">{{ po.supplier_name || po.supplier }}</span></ListCell>
                    <ListCell class="text-sm text-ink-gray-7">{{ formatDate(po.transaction_date) }}</ListCell>
                    <ListCell class="justify-end text-sm font-medium text-ink-gray-9">
                      {{ formatCurrency(po.grand_total) }}
                    </ListCell>
                    <ListCell class="justify-end gap-2 text-sm text-ink-gray-9">
                      <span v-if="Number.isFinite(po.days_pending)" class="relative h-1.5 w-14 shrink-0 rounded-full bg-surface-gray-2" aria-hidden="true">
                        <span class="block h-full rounded-full bg-accent" :style="{ width: `${markPct(po.days_pending as number, pendingScale)}%` }"></span>
                        <span v-for="mark in [PENDING_MARKS.good, PENDING_MARKS.warn]" :key="mark" class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-7" :style="{ left: `${markPct(mark, pendingScale)}%` }"></span>
                      </span>
                      <span class="flex w-16 justify-end">
                        <StatusDot v-if="isAlert(pendingSeverity(po.days_pending))" :severity="pendingSeverity(po.days_pending)" :label="formatCount(po.days_pending)" />
                        <template v-else>{{ formatCount(po.days_pending) }}</template>
                      </span>
                    </ListCell>
                    <ListCell class="text-sm text-ink-gray-7">{{ po.status }}</ListCell>
                  </ListRow>
                </ListRows>
                <template v-if="Number.isFinite(purchaseData.pending_count)">
                  <ListRow v-if="(purchaseData.pending_count as number) > Math.min(15, purchaseData.pending_pos?.length ?? 0)" class="bg-surface-gray-1 py-2">
                    <ListCell class="col-span-full justify-center text-sm text-ink-gray-7">+ {{ formatCount((purchaseData.pending_count as number) - Math.min(15, purchaseData.pending_pos?.length ?? 0)) }} more pending purchase orders not listed</ListCell>
                  </ListRow>
                  <ListRow class="py-3">
                    <ListCell class="col-span-3 text-sm font-semibold text-ink-gray-9">Total</ListCell>
                    <ListCell class="justify-end text-sm font-semibold text-ink-gray-9">{{ Number.isFinite(purchaseData.pending_value) ? formatCurrency(purchaseData.pending_value) : NO_VALUE }}</ListCell>
                  </ListRow>
                </template>
              </List>
              <ShowAllRow v-model="expanded.pendingPos" :total="Math.min(15, purchaseData.pending_pos?.length ?? 0)" />
            </div>
            <div v-else class="py-6 text-center text-sm text-ink-gray-7">No pending purchase orders</div>
          </div>
        </div>

        <!-- Tab 4: Price intelligence -->
        <div v-if="activeTab === 'pricing'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.pricing" />
          <StatStrip class="sm:!grid-cols-3" :items="pricingStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefActionItems(tabBriefs.pricing).length" :items="briefActionItems(tabBriefs.pricing)" title="Next steps" :level="2" />

          <!-- One table per item: the range plot replaces the two card lists that repeated the same rows. -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader
              variant="caption"
              title="Purchase price range by item"
              :hint="`Rates per stock UOM${inCur}. Line is lowest to highest rate, tick is the average, dot is the last rate. Select an item for its purchases`"
              :level="2"
            />
            <div v-if="priceData.price_variance_items?.length" class="mt-4 overflow-x-auto">
              <List aria-label="Purchase price range by item" class="tnum list-row-px-4 min-w-[1040px]" :columns="['minmax(11rem,2fr)', 'minmax(5rem,1fr)', '5rem', 'minmax(7rem,1fr)', '5.5rem', '5.5rem', '5rem', '7.5rem', '7.5rem', '7.5rem']">
                <ListHeader class="bg-surface-gray-1 [&>*]:text-ink-gray-7 [&>*]:font-medium">
                  <ListHeaderCell class="text-sm text-ink-gray-7">Item</ListHeaderCell>
                  <ListHeaderCell class="text-sm text-ink-gray-7">Category</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Purchases</ListHeaderCell>
                  <ListHeaderCell class="text-sm text-ink-gray-7" title="Lowest to highest rate paid; tick is the average, dot is the last rate">Range</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Average rate</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Last rate</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7" title="Highest minus lowest rate, as a percentage of the average rate">Range, %</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Last vs average</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7" title="Last purchase against the purchase before it, same item, per stock UOM">Last vs previous</ListHeaderCell>
                  <ListHeaderCell class="justify-end text-sm text-ink-gray-7">Potential savings</ListHeaderCell>
                </ListHeader>
                <ListRows :items="capRows('priceVariance', priceData.price_variance_items)" row-key="item_code" v-slot="{ item }">
                  <ListRow class="py-3" @click="openItemPurchases(item)">
                    <ListCell>
                      <button type="button" :class="LINK_BUTTON_CLASS" class="min-w-0 truncate" @click.stop="openItemPurchases(item)">
                        {{ item.item_name || item.item_code }}
                      </button>
                    </ListCell>
                    <ListCell class="text-sm text-ink-gray-7"><span class="truncate">{{ groupLabel(item.item_group) }}</span></ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-7">{{ formatCount(item.purchase_count) }}</ListCell>
                    <ListCell>
                      <div class="relative h-4 w-full" role="img" :aria-label="priceRangeAria(item)">
                        <div class="absolute inset-x-0 top-1/2 h-px bg-surface-gray-5"></div>
                        <span class="absolute top-0.5 h-3 w-px bg-surface-gray-7" :style="{ left: `${priceMark(item, item.avg_rate)}%` }"></span>
                        <span class="absolute top-1/2 -ml-1 -mt-1 size-2 rounded-full bg-surface-gray-7" :style="{ left: `${priceMark(item, item.last_rate)}%` }"></span>
                      </div>
                    </ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-9">{{ formatCurrency(item.avg_rate) }}</ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-9">{{ formatCurrency(item.last_rate) }}</ListCell>
                    <ListCell class="justify-end text-sm text-ink-gray-7">{{ formatPercent(item.price_range_pct) }}</ListCell>
                    <ListCell class="justify-end">
                      <span :class="item.price_variance_pct == null ? 'text-ink-gray-7' : deltaInk(item.price_variance_pct, { higherIsBetter: false })" class="text-sm font-medium">
                        {{ fmtSigned(item.price_variance_pct) }}
                      </span>
                    </ListCell>
                    <ListCell class="justify-end">
                      <span :class="item.change_vs_previous_pct == null ? 'text-ink-gray-7' : deltaInk(item.change_vs_previous_pct, { higherIsBetter: false })" class="text-sm font-medium">
                        {{ fmtSigned(item.change_vs_previous_pct) }}
                      </span>
                    </ListCell>
                    <ListCell class="justify-end text-sm font-medium text-ink-gray-9">
                      {{ formatCurrency(item.potential_savings) }}
                    </ListCell>
                  </ListRow>
                </ListRows>
              </List>
              <ShowAllRow v-model="expanded.priceVariance" :total="priceData.price_variance_items?.length ?? 0" />
            </div>
            <div v-else class="py-6 text-center text-sm text-ink-gray-7">No price variance data available</div>
          </div>
        </div>

        <!-- Tab 5: Risk analysis -->
        <div v-if="activeTab === 'risks'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.risks" />
          <StatStrip :items="risksStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefActionItems(tabBriefs.risks).length" :items="briefActionItems(tabBriefs.risks)" title="Next steps" :level="2" />

          <!-- Risk score -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Procurement risk score and its components" hint="0-100, lower is better; default limits of this dashboard" :level="2" />
            <p class="mt-1 text-sm text-ink-gray-7">Based on concentration, single-source, and overdue payment risks.</p>
            <div class="relative mt-4 h-1.5 rounded-full bg-surface-gray-2" role="img" :aria-label="riskScoreAria">
              <div v-if="Number.isFinite(riskData.risk_score)" class="h-full rounded-full bg-accent" :style="{ width: `${Math.min(100, Math.max(0, riskData.risk_score as number))}%` }"></div>
              <span v-for="mark in [RISK_THRESHOLDS.good, RISK_THRESHOLDS.warn]" :key="mark"
                    class="absolute -top-1 h-3.5 w-px bg-surface-gray-7" :style="{ left: `${mark}%` }" aria-hidden="true"></span>
            </div>
            <p class="mt-2 text-sm text-ink-gray-7">
              Marks at {{ RISK_THRESHOLDS.good }} and {{ RISK_THRESHOLDS.warn }}, the default limits of this dashboard: low risk up to {{ RISK_THRESHOLDS.good }}, medium up to {{ RISK_THRESHOLDS.warn }}, high above.
            </p>

            <!-- Components share one 0-35 scale; the tick marks each component's own maximum. Text carries the value. -->
            <ul class="mt-6 space-y-3">
              <li v-for="comp in riskComponentRows" :key="comp.key">
                <div class="flex items-center justify-between text-sm">
                  <span class="text-ink-gray-7">{{ comp.label }}</span>
                  <span class="tnum font-medium text-ink-gray-9">{{ formatCount(comp.value, { decimals: 1 }) }} / {{ comp.max }}</span>
                </div>
                <div class="relative mt-1 h-1.5 rounded-full bg-surface-gray-2" aria-hidden="true">
                  <div v-if="comp.pct != null" class="h-full rounded-full bg-accent" :style="{ width: `${comp.pct}%` }"></div>
                  <span class="absolute -top-0.5 h-2.5 w-px bg-surface-gray-7" :style="{ left: `${comp.capPct}%` }"></span>
                </div>
              </li>
            </ul>
            <p class="mt-3 text-sm text-ink-gray-7">All three bars use one 0-{{ COMPONENT_SCALE }} scale; the tick is each component's maximum.</p>
          </div>

          <div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
            <!-- Supplier concentration -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Supplier spend concentration" hint="Share of period spend, bars on a 0-100% scale, with the running total" :level="2" />
              <div v-if="concentrationRowsView.length" class="mt-4 divide-y divide-outline-gray-1">
                <div v-for="sup in concentrationRowsView" :key="sup.supplier" class="flex items-center gap-3 py-2.5">
                  <div class="min-w-0 flex-1">
                    <div class="truncate text-sm font-medium text-ink-gray-9">{{ supplierLabel(sup) }}</div>
                    <div class="tnum text-sm text-ink-gray-7">{{ formatCurrency(sup.spend) }} spend, running total {{ formatPercent(sup.cum) }}</div>
                    <div class="mt-1 h-1.5 rounded-full bg-surface-gray-2" aria-hidden="true">
                      <div class="h-full rounded-full bg-accent" :style="{ width: `${sup.width}%` }"></div>
                    </div>
                  </div>
                  <div class="flex shrink-0 flex-col items-end gap-0.5">
                    <div class="tnum text-sm font-semibold text-ink-gray-9">{{ formatPercent(sup.concentration_pct) }}</div>
                    <StatusDot v-if="isAlert(prioritySeverity(sup.risk_level))" :severity="prioritySeverity(sup.risk_level)" :label="sup.risk_level ?? ''" class="text-sm" />
                  </div>
                </div>
              </div>
              <div v-else class="py-6 text-center text-sm text-ink-gray-7">No supplier concentration data</div>
            </div>

            <!-- Single-source items -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Single-source items" hint="Select an item for its purchases" :level="2" />
              <div v-if="riskData.single_source_items?.length" class="mt-4 space-y-2">
                <div v-for="item in capRows('singleSource', riskData.single_source_items, 8)" :key="item.item_code"
                     :class="ROW_BUTTON_CLASS"
                     class="!justify-between !gap-3 !p-2"
                     role="button"
                     tabindex="0"
                     @click="openItemPurchases(item)"
                     @keydown.enter.prevent="openItemPurchases(item)"
                     @keydown.space.prevent="openItemPurchases(item)">
                  <div class="min-w-0">
                    <div class="truncate text-sm font-medium text-ink-gray-9">{{ item.item_name || item.item_code }}</div>
                    <div class="truncate text-sm text-ink-gray-7">{{ item.only_supplier }}</div>
                  </div>
                  <div class="tnum shrink-0 text-sm font-medium text-ink-gray-9">{{ formatCurrency(item.total_spend) }}</div>
                </div>
                <ShowAllRow v-model="expanded.singleSource" :total="riskData.single_source_items.length" :limit="8" />
              </div>
              <div v-else class="py-6 text-center text-sm text-ink-gray-7">No single-source items found</div>
            </div>
          </div>

          <!-- Payment exposure -->
          <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <SectionHeader variant="caption" title="Payment exposure" :hint="`${formatCurrency(riskData.total_outstanding)} outstanding, current`" :level="2" />
            <div class="mt-4 grid grid-cols-1 items-start gap-6 md:grid-cols-2">
              <div class="min-w-0">
                <h3 class="mb-3 text-sm font-semibold text-ink-gray-8">Outstanding by supplier</h3>
                <div v-if="riskData.payment_exposure?.length" class="space-y-2">
                  <div v-for="pay in riskData.payment_exposure?.slice(0, 8)" :key="pay.supplier"
                       class="flex items-center justify-between gap-3 rounded bg-surface-gray-1 p-2">
                    <span class="min-w-0 truncate text-sm text-ink-gray-9">{{ supplierLabel(pay) }}</span>
                    <span class="tnum shrink-0 text-sm font-medium text-ink-gray-9">{{ formatCurrency(pay.outstanding) }}</span>
                  </div>
                </div>
                <div v-else class="py-6 text-center text-sm text-ink-gray-7">No outstanding payments</div>
              </div>
              <div class="min-w-0">
                <h3 class="mb-3 text-sm font-semibold text-ink-gray-8">
                  <button type="button" :class="LINK_BUTTON_CLASS" class="block !font-semibold" @click="openOverdueInvoices">
                    Overdue invoices ({{ formatCount(riskData.overdue_count) }})
                  </button>
                </h3>
                <div v-if="riskData.overdue_invoices?.length" class="space-y-2">
                  <div v-for="inv in riskData.overdue_invoices?.slice(0, 8)" :key="inv.name"
                       class="flex items-center justify-between gap-3 rounded bg-surface-gray-1 p-2">
                  <div class="min-w-0">
                    <div class="flex items-baseline gap-3">
                      <button type="button" :class="LINK_BUTTON_CLASS" class="text-sm" @click="openOverdueInvoices">
                        {{ inv.name }}
                      </button>
                      <button type="button" class="rounded text-sm text-ink-gray-7 underline"
                              :aria-label="`Open purchase invoice ${inv.name}`"
                              @click="openDocument('Purchase Invoice', inv.name)">
                        Open document
                      </button>
                    </div>
                    <div class="truncate text-sm text-ink-gray-7">{{ inv.supplier_name || inv.supplier }}</div>
                  </div>
                    <div class="flex shrink-0 flex-col items-end gap-0.5">
                      <div class="tnum text-sm font-medium text-ink-gray-9">{{ formatCurrency(inv.outstanding_amount) }}</div>
                      <StatusDot :severity="scoreSeverity(inv.days_overdue, { good: 0, warn: 30, higherIsBetter: false })" :label="`${fmtDays(inv.days_overdue)} overdue`" class="text-sm" />
                    </div>
                  </div>
                  <div v-if="(riskData.overdue_count ?? 0) > 8" class="flex justify-center border-t border-outline-gray-1 p-2">
                    <Button size="sm" variant="ghost" @click="openOverdueInvoices">Show all {{ formatCount(riskData.overdue_count) }}</Button>
                  </div>
                </div>
                <div v-else class="py-6 text-center text-sm text-ink-gray-7">No overdue invoices</div>
              </div>
            </div>
          </div>
        </div>

        <!-- Tab 6: Forecasts and planning -->
        <div v-if="activeTab === 'forecasts'" class="flex min-w-0 flex-col gap-6">
          <InsightBanner :brief="tabBriefs.forecasts" />
          <StatStrip class="sm:!grid-cols-3" :items="forecastStrip" :currency="baseCurrency" />
          <AttentionList v-if="briefActionItems(tabBriefs.forecasts).length" :items="briefActionItems(tabBriefs.forecasts)" title="Next steps" :level="2" />

          <div v-if="forecastData.status === 'insufficient_data'" class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
            <p class="text-ink-gray-8">{{ forecastData.message }}</p>
          </div>

          <div v-else class="flex min-w-0 flex-col gap-6">
            <div class="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <!-- Historical trend and forecast -->
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Monthly spend, actual and forecast" :hint="`Last 24 complete months and 3 forecast months (hatched)${commaCur}. Not affected by the period filter`" :level="2" />
                <IntelligenceChart v-if="forecastData.historical?.length" class="mt-4 h-64 sm:h-72" :config="historicalSpendConfig" :value-format="(v) => formatMoney(v, baseCurrency, { compact: true })" />
                <div v-else class="flex h-48 items-center justify-center text-sm text-ink-gray-7">
                  No historical data available
                </div>
                <table v-if="forecastData.historical?.length" class="sr-only">
                  <caption>Monthly spend history and forecast</caption>
                  <thead>
                    <tr>
                      <th scope="col">Month</th>
                      <th scope="col">Actual spend</th>
                      <th scope="col">Forecast spend</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="row in historyChartData" :key="row.period">
                      <th scope="row">{{ row.period }}</th>
                      <td>{{ formatCurrency(row.Actual) }}</td>
                      <td>{{ formatCurrency(row.Forecast) }}</td>
                    </tr>
                  </tbody>
                </table>
                <p v-if="historyNote && !historyTrim.rows.length" class="mt-3 text-sm text-ink-gray-7">{{ historyNote }}</p>
              </div>

              <!-- Spend forecast -->
              <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
                <SectionHeader variant="caption" title="Spend forecast, next 3 months" :hint="`Linear trend${commaCur}`" :level="2" />
                <div v-if="forecastData.forecasts?.length" class="mt-4 space-y-3">
                  <div v-for="forecast in forecastData.forecasts" :key="forecast.period"
                       class="flex items-center gap-4 rounded-lg bg-surface-gray-1 p-3">
                    <div class="min-w-0 flex-1 text-sm font-medium text-ink-gray-9">{{ formatPeriod(forecast.period) }}</div>
                    <div class="tnum text-lg font-semibold text-ink-gray-9">
                      {{ formatCurrency(forecast.predicted_spend) }}
                    </div>
                  </div>
                  <div class="flex items-center justify-between border-t border-outline-gray-1 px-3 pt-3">
                    <span class="text-sm font-medium text-ink-gray-7">Total</span>
                    <span class="tnum text-lg font-semibold text-ink-gray-9">{{ formatCurrency(forecastTotal) }}</span>
                  </div>
                </div>
                <div v-else class="py-6 text-center text-sm text-ink-gray-7">No forecast data available</div>
              </div>
            </div>

            <!-- Category run-rate -->
            <div class="min-w-0 rounded-lg border border-outline-gray-1 bg-card p-4 md:p-6">
              <SectionHeader variant="caption" title="Category run-rate, next 3 months" :hint="`Trailing 12-month average x 3, flat${commaCur}`" :level="2" />
              <div v-if="forecastData.category_forecast?.length" class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                <div v-for="cat in forecastData.category_forecast" :key="cat.category"
                     class="flex items-center justify-between gap-3 rounded-lg bg-surface-gray-1 p-3">
                  <div class="min-w-0">
                    <div class="truncate text-sm font-medium text-ink-gray-9">{{ tidyName(cat.category) }}</div>
                    <div class="tnum text-sm text-ink-gray-7">Average {{ formatCurrency(cat.avg_monthly_spend) }} a month</div>
                  </div>
                  <div class="tnum shrink-0 text-lg font-semibold text-ink-gray-9">
                    {{ formatCurrency(cat.forecast_3m) }}
                  </div>
                </div>
              </div>
              <div v-else class="py-6 text-center text-sm text-ink-gray-7">No category forecast data</div>
            </div>
          </div>
        </div>

        <p v-if="activeTab !== 'spend' && hasData" class="text-sm text-ink-gray-7">
          Source: {{ SOURCES.join('; ') }}. {{ FOOTNOTE }}<template v-if="retrieved"> Retrieved {{ retrieved }}.</template>
        </p>
      </div>
    </IntelligenceDashboardShell>

    <IntelligenceDrillDown
      v-model:show="drillDown.show.value"
      :title="drillDown.title.value"
      :columns="drillDown.columns.value"
      :rows="drillDown.rows.value"
      :loading="drillDown.loading.value"
      :error="drillDown.error.value"
      :is-permission-error="drillDown.isPermissionError.value"
      :total="drillDown.total.value"
      :page="drillDown.page.value"
      @next-page="drillDown.nextPage()"
      @prev-page="drillDown.prevPage()"
      @close="drillDown.close()"
      @retry="drillDown.retry()"
    />
  </div>
</template>

<script setup lang="ts">
import IntelligenceChart from '../components/IntelligenceChart.vue'
import OverviewTemplate from '../components/OverviewTemplate.vue'
import OverviewEmptyState from '../components/OverviewEmptyState.vue'
defineOptions({ name: 'ProcurementIntelligence' })
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Button, Tabs } from 'frappe-ui'
import { tidyName } from '../helpers/names'
import ShowAllRow from '../components/ShowAllRow.vue'
import RefreshButton from '../components/RefreshButton.vue'
import { List, ListCell, ListHeader, ListHeaderCell, ListRow, ListRows } from 'frappe-ui/list'
import { useQueryIndex, useQueryParam } from '../composables/useQueryParam'
import {
  scoreSeverity, deltaInk, prioritySeverity, type Severity,
} from '../utils/status'
import IntelligenceDateFilter from '../components/IntelligenceDateFilter.vue'
import { useDrillDown } from '../composables/useDrillDown'
import IntelligenceDrillDown from '../components/IntelligenceDrillDown.vue'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import { useIntelligenceDashboard } from '../composables/useIntelligenceDashboard'
import SectionHeader from '../components/SectionHeader.vue'
import type { Brief } from '../components/TabBrief.vue'
import InsightBanner from '../components/InsightBanner.vue'
import AttentionList, { type AttentionItem } from '../components/AttentionList.vue'
import StatusDot from '../components/StatusDot.vue'
import { briefActionItems, headlineOnlyBriefs } from '../helpers/briefActions'
import StatStrip, { type StatItem } from '../components/StatStrip.vue'
import { dashboardTitle } from '../helpers/dashboards'
import { fmtDays, fmtInt, fmtSigned, formatCount, formatDate, formatMoney, formatPercent, NO_VALUE } from '../utils/format'
import { DEFAULT_DATE_RANGES } from '../utils/dateRangePresets'
import { formatPeriod } from '../components/financial/format'
import { capRowsOf, concentrationRows, priceMark, riskLabel, topScoredSuppliers, trimEmptyMonths } from './procurementLogic'

const route = useRoute()


/** One calendar month of spend; `partial` for a month cut by the window start or still in progress. */
interface SpendMonthRow { period: string; spend: number; partial?: boolean }
/** Spend by category row. */
interface CategoryRow { category: string; spend?: number; pct_of_total: number }
/** Top supplier by spend row. */
interface TopSupplierRow {
  supplier: string
  supplier_name?: string
  invoice_count?: number
  spend: number
  pct_of_total: number
}
/** Supplier performance scorecard row. Every rate is null when the supplier has no data for it. */
interface SupplierPerfRow {
  supplier: string
  supplier_name?: string
  on_time_rate?: number | null
  quality_rate?: number | null
  avg_lead_time?: number | null
  po_count?: number
  total_value?: number
  overall_score?: number | null
}
/** Purchase order status summary row. */
interface POStatusRow { status: string; count: number; value: number }
/** Monthly PO trend row. */
interface POMonthRow { period: string; po_value: number; po_count?: number; partial?: boolean }
/** Pending purchase order row. */
interface PendingPORow {
  name: string
  supplier?: string
  supplier_name?: string
  transaction_date?: string
  grand_total?: number
  days_pending?: number
  status?: string
}
/** Item price variance / analysis row. */
interface PriceVarianceItem {
  item_code: string
  item_name?: string
  item_group?: string
  purchase_count?: number
  avg_rate?: number
  last_rate?: number
  min_rate?: number
  max_rate?: number
  price_variance_pct?: number
  previous_rate?: number | null
  change_vs_previous_pct?: number | null
  price_range_pct?: number
  potential_savings?: number
}
/** Supplier concentration risk row. */
interface SupplierConcentrationRow {
  supplier: string
  supplier_name?: string
  spend?: number
  concentration_pct?: number
  risk_level?: string
}
/** Single-source item row. */
interface SingleSourceItem { item_code: string; item_name?: string; only_supplier?: string; total_spend?: number }
/** Payment exposure by supplier row. */
interface PaymentExposureRow { supplier: string; supplier_name?: string; outstanding?: number }
/** Overdue invoice row. */
interface OverdueInvoiceRow { name: string; supplier?: string; supplier_name?: string; outstanding_amount?: number; days_overdue?: number }
/** Spend forecast row. */
interface ForecastRow { period: string; predicted_spend?: number }
/** Category-level run-rate row. */
interface CategoryForecastRow { category: string; avg_monthly_spend?: number; forecast_3m?: number }

/** Typed spend overview sub-section from procurement_intelligence endpoint. */
interface SpendData {
  total_spend?: number | null
  category_total?: number | null
  /** % change vs the preceding window of equal length; null when there is no comparable base. */
  prior_period_growth?: number | null
  /** % change vs the preceding window; null when there is no comparable base. */
  invoice_count_change?: number | null
  supplier_count_change?: number | null
  avg_invoice_change?: number | null
  invoice_count?: number
  supplier_count?: number
  monthly_trend?: SpendMonthRow[]
  by_category?: CategoryRow[]
  top_suppliers?: TopSupplierRow[]
}
/** Typed supplier performance sub-section. */
interface SupplierData {
  avg_lead_time?: number | null
  avg_on_time_rate?: number | null
  avg_score?: number | null
  avg_quality_rate?: number | null
  quality_status?: 'success' | 'not_implemented' | string
  top_performers?: SupplierPerfRow[]
  bottom_performers?: SupplierPerfRow[]
  /** Suppliers with fewer than the minimum purchase orders, left out of the scores. */
  excluded_suppliers?: number
  eligible_suppliers?: number
  all_suppliers?: SupplierPerfRow[]
}
/** Typed purchase analytics sub-section. */
interface PurchaseData {
  avg_mr_to_po_days?: number | null
  avg_po_to_grn_days?: number | null
  avg_grn_to_invoice_days?: number | null
  total_po_count?: number
  overdue_po_count?: number
  /** % change in PO-to-receipt days vs the preceding window. */
  po_to_grn_change?: number | null
  pending_count?: number
  pending_value?: number
  po_status_summary?: POStatusRow[]
  monthly_trend?: POMonthRow[]
  pending_pos?: PendingPORow[]
}
/** Typed price intelligence sub-section. */
interface PriceData {
  items_analyzed?: number
  price_increases_count?: number
  total_potential_savings?: number
  price_increases?: PriceVarianceItem[]
  volatile_items?: PriceVarianceItem[]
  price_variance_items?: PriceVarianceItem[]
}
/** The three bounded parts of the risk score (max 35 / 35 / 30). */
interface RiskComponents {
  concentration?: number | null
  single_source?: number | null
  overdue?: number | null
}
/** Typed procurement risk analysis sub-section. */
interface ProcurementRiskData {
  risk_score?: number | null
  risk_components?: RiskComponents
  single_source_count?: number
  single_source_value?: number
  total_outstanding?: number
  overdue_count?: number
  supplier_concentration?: SupplierConcentrationRow[]
  single_source_items?: SingleSourceItem[]
  payment_exposure?: PaymentExposureRow[]
  overdue_invoices?: OverdueInvoiceRow[]
}
/** Typed forecasts & planning sub-section. */
interface ForecastData {
  avg_monthly_spend?: number | null
  trend_direction?: string
  trend_amount?: number
  status?: string
  message?: string
  forecasts?: ForecastRow[]
  category_forecast?: CategoryForecastRow[]
  historical?: SpendMonthRow[]
}

const PROC_ENDPOINT = 'nakhoda.api.intelligence.procurement.get_procurement_detail'
const drillDown = useDrillDown()

const dateFilter = useQueryParam('range', '12m')

const tabIds = ['spend', 'suppliers', 'analytics', 'pricing', 'risks', 'forecasts']
const tabIndex = useQueryIndex('tab', tabIds)

const tabs = [
  { label: 'Spend overview', value: 'spend' },
  { label: 'Supplier performance', value: 'suppliers' },
  { label: 'Purchase analytics', value: 'analytics' },
  { label: 'Purchase prices', value: 'pricing' },
  { label: 'Risk analysis', value: 'risks' },
  { label: 'Forecasts and planning', value: 'forecasts' },
]
// Risk Score KPI card (above) navigates here on click -- it's a blended
// 0-100 composite (concentration/single-source/payment risk), not a single
// countable metric, so a tab jump reads better than a record-list
// drill-down (TODOS.md, 2026-08-17 drill-down/coverage audit). Looked up
// by value rather than hardcoded so a future tab reorder can't silently
// point the click at the wrong tab.
const RISKS_TAB_INDEX = tabs.findIndex(t => t.value === 'risks')

const tabDefs = tabs.map((t, value) => ({ label: t.label, value }))
const activeTab = computed(() => tabs[tabIndex.value]?.value ?? 'spend')

/** Typed payload from procurement_intelligence endpoint. */
interface ProcurementData {
  spend_overview?: SpendData
  supplier_performance?: SupplierData
  purchase_analytics?: PurchaseData
  price_intelligence?: PriceData
  risk_analysis?: ProcurementRiskData
  forecasts?: ForecastData
  generated_at?: string
  base_currency?: string
  company?: string
  tab_briefs?: Record<string, Brief>
  date_filter?: string
  /** `start` is null when the window is all history. */
  period?: { start: string | null; end: string }
}

const {
  data: procurementData,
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
} = useIntelligenceDashboard<ProcurementData>({
  url: 'nakhoda.api.intelligence.procurement.procurement_intelligence',
  params: computed(() => ({ date_filter: dateFilter.value })),
  cache: 'procurement-intelligence',
})

// Data sub-sections are derived from the unwrapped payload; no separate refs.
const spendData = computed(() => procurementData.value?.spend_overview ?? ({} as SpendData))
const supplierData = computed(() => procurementData.value?.supplier_performance ?? ({} as SupplierData))
const purchaseData = computed(() => procurementData.value?.purchase_analytics ?? ({} as PurchaseData))
// Surface the backend's explicit "no quality data on this site" signal so
// the dashboard can label the Quality tile and supplier rows accordingly
// rather than rendering a misleading "100%" everywhere.
const qualityStatus = computed(() => supplierData.value.quality_status ?? 'success')
const priceData = computed(() => procurementData.value?.price_intelligence ?? ({} as PriceData))
const riskData = computed(() => procurementData.value?.risk_analysis ?? ({} as ProcurementRiskData))
const forecastData = computed(() => procurementData.value?.forecasts ?? ({} as ForecastData))
const baseCurrency = computed(() => procurementData.value?.base_currency)
// Hints name the currency only when the payload carries one: ' in KES', ', KES', or nothing.
const inCur = computed(() => (baseCurrency.value ? ` in ${baseCurrency.value}` : ''))
const commaCur = computed(() => (baseCurrency.value ? `, ${baseCurrency.value}` : ''))
const lastUpdated = computed(() => procurementData.value?.generated_at ?? null)
const tabBriefs = computed(() => headlineOnlyBriefs(procurementData.value?.tab_briefs))
const toneOf = (s: Severity): StatItem['tone'] => (s === 'critical' || s === 'high' ? 'neg' : s === 'medium' ? 'warn' : undefined)
const isAlert = (s: Severity) => s === 'medium' || s === 'high' || s === 'critical'
const outOf100 = (v: number | null | undefined) => (Number.isFinite(v) ? `${scoreLabel(v)}/100` : null)

// The verdict states spend and its growth; the strip holds volumes and service levels, each against a comparison.
const spendStrip = computed<StatItem[]>(() => {
  const s = spendData.value
  const onTime = supplierData.value.avg_on_time_rate
  // Prior-period changes compare against the same window a year earlier only for the 12-month range.
  const deltaLabel = priorPeriodLabel(dateFilter.value)
  const basis = dateFilter.value === '12m' ? { deltaBasis: 'PY' as const } : {}
  return [
    { label: 'Invoices', value: fmtInt(s.invoice_count), delta: s.invoice_count_change, deltaLabel, ...basis },
    { label: 'Active suppliers', value: fmtInt(s.supplier_count), delta: s.supplier_count_change, deltaLabel, ...basis },
    {
      label: 'Average invoice',
      amount: s.total_spend && s.invoice_count ? s.total_spend / s.invoice_count : null,
      delta: s.avg_invoice_change,
      deltaLabel,
      ...basis,
    },
    {
      label: 'On-time delivery',
      percent: onTime ?? null,
      target: onTime == null ? undefined : `${RATE_THRESHOLDS.good}%`,
      tone: toneOf(onTimeSeverity.value),
    },
    {
      label: 'PO to receipt',
      value: fmtDays(purchaseData.value.avg_po_to_grn_days),
      delta: purchaseData.value.po_to_grn_change,
      deltaLabel,
      ...basis,
      higherIsBetter: false,
    },
  ]
})
const suppliersStrip = computed<StatItem[]>(() => [
  {
    label: 'Suppliers scored',
    value: fmtInt(supplierData.value.all_suppliers?.length || null),
    sublabel: supplierData.value.excluded_suppliers != null
      ? `Top by spend, 2+ POs; ${fmtInt(supplierData.value.excluded_suppliers)} with fewer not scored`
      : 'Top by spend, 2+ POs',
  },
  { label: 'Average score', value: outOf100(supplierData.value.avg_score) },
  { label: 'Average on-time rate', percent: supplierData.value.avg_on_time_rate ?? null },
  {
    label: 'Average quality rate',
    percent: qualityStatus.value === 'not_implemented' ? null : (supplierData.value.avg_quality_rate ?? null),
    sublabel: qualityStatus.value === 'not_implemented' ? 'Not tracked on this site' : undefined,
  },
  { label: 'Average lead time', value: fmtDays(supplierData.value.avg_lead_time) },
])
const risksStrip = computed<StatItem[]>(() => [
  { label: 'Risk score', value: outOf100(riskData.value.risk_score), sublabel: getRiskLabel(riskData.value.risk_score), tone: toneOf(riskSeverity.value) },
  { label: 'Single-source items', value: fmtInt(riskData.value.single_source_count), sublabel: 'Only one supplier' },
  { label: 'Single-source spend', amount: riskData.value.single_source_value ?? null, sublabel: 'In period' },
  { label: 'Overdue invoices', value: fmtInt(riskData.value.overdue_count), sublabel: 'Past due date' },
])
const analyticsStrip = computed<StatItem[]>(() => [
  { label: 'Total POs', value: fmtInt(purchaseData.value.total_po_count), sublabel: 'Ordered in period' },
  {
    label: 'Overdue POs (current)',
    value: fmtInt(purchaseData.value.overdue_po_count),
    sublabel: 'Past expected date, not closed',
    tone: (purchaseData.value.overdue_po_count ?? 0) > 0 ? 'warn' : undefined,
  },
  {
    label: 'Material request to PO',
    value: fmtDays(purchaseData.value.avg_mr_to_po_days),
    sublabel: purchaseData.value.avg_mr_to_po_days == null ? 'No material request links' : 'Average processing time',
  },
  { label: 'PO to goods receipt', value: fmtDays(purchaseData.value.avg_po_to_grn_days), sublabel: 'Average delivery time' },
  { label: 'Goods receipt to invoice', value: fmtDays(purchaseData.value.avg_grn_to_invoice_days), sublabel: 'Average invoice time' },
])
const pricingStrip = computed<StatItem[]>(() => [
  { label: 'Items analyzed', value: fmtInt(priceData.value.items_analyzed), sublabel: 'Stock items purchased in period' },
  { label: 'Items with price increases', value: fmtInt(priceData.value.price_increases_count), sublabel: 'Last price over 5% above average' },
  { label: 'Potential savings', amount: priceData.value.total_potential_savings ?? null },
])
const forecastTotal = computed(() => (forecastData.value.forecasts ?? []).reduce((s, f) => s + (f.predicted_spend ?? 0), 0))
const forecastStrip = computed<StatItem[]>(() => [
  { label: 'Average monthly spend', amount: forecastData.value.avg_monthly_spend ?? null, sublabel: 'Last 6 complete months' },
  { label: 'Trend direction', value: trendLabel.value, sublabel: forecastData.value.trend_amount ? `${formatCurrency(forecastData.value.trend_amount)} a month` : undefined },
  { label: 'Months in fit', value: fmtInt(completeMonthCount.value), sublabel: 'Complete months' },
])

const unitLabel = computed(() => procurementData.value?.company ?? '')
const measureLabel = computed(() => `Purchase spend${inCur.value}`)
const periodLabel = computed(() => {
  const period = procurementData.value?.period
  if (!period) return ''
  return `${period.start ? formatDate(period.start) : 'all history'}..${formatDate(period.end)} AC`
})
const SOURCES = ['ERPNext Purchase Invoice', 'ERPNext Purchase Order', 'ERPNext Purchase Receipt', 'ERPNext Purchase Invoice Item']
// A computed, not a constant: it reads the thresholds declared just below.
const FOOTNOTE = computed(
  () => `On-time (default limits of this dashboard): ${RATE_THRESHOLDS.good}% and above is good, below ${RATE_THRESHOLDS.warn}% is poor. Risk score is 0-100, lower is better. Pending purchase orders: marks at ${PENDING_MARKS.good} and ${PENDING_MARKS.warn} days. Months cut from a monthly chart are named in its numbered notes.`,
)
const retrieved = computed(() => procurementData.value?.generated_at?.slice(0, 10) ?? '')

// Score thresholds shared by the KPI strip and the attention list so both rate alike.
const RATE_THRESHOLDS = { good: 90, warn: 70 } as const
/** Days a purchase order may stay pending before it is flagged, and before it is late. */
const PENDING_MARKS = { good: 7, warn: 14 } as const
const RISK_THRESHOLDS = { good: 30, warn: 60, higherIsBetter: false } as const

const onTimeSeverity = computed(() => scoreSeverity(supplierData.value.avg_on_time_rate, RATE_THRESHOLDS))
const riskSeverity = computed(() => scoreSeverity(riskData.value.risk_score, RISK_THRESHOLDS))
const pendingSeverity = (days: number | undefined) => scoreSeverity(days, { ...PENDING_MARKS, higherIsBetter: false })
/** Pending bars share one 0 to max scale, never shorter than twice the late mark so both marks show. */
const pendingScale = computed(() =>
  Math.max(PENDING_MARKS.warn * 2, ...(purchaseData.value.pending_pos ?? []).map(p => p.days_pending ?? 0)),
)
const markPct = (value: number, scale: number) => Math.min(100, Math.max(0, (value / scale) * 100))

// Formatting helpers
const formatCurrency = (value: number | null | undefined) => formatMoney(value, baseCurrency.value, { compact: true })
const scoreLabel = (value: number | null | undefined) => formatCount(value, { decimals: 1 })

const supplierLabel = (s: { supplier: string; supplier_name?: string }) => s.supplier_name || s.supplier
/** Supplier scores, best first, on the 0-100 score scale; the mark is the average over all scored suppliers. */
const supplierScoreRows = computed(() => topScoredSuppliers(supplierData.value.all_suppliers))
const supplierScoreConfig = computed(() => {
  const avg = supplierData.value.avg_score
  return {
    title: '',
    swapXY: true,
    data: supplierScoreRows.value.map(s => ({ supplier: supplierLabel(s), Score: s.overall_score as number })),
    xAxis: { key: 'supplier', type: 'category' as const },
    yAxis: { title: 'Performance score, 0-100', yMin: 0 },
    series: [{ name: 'Score', type: 'bar' as const, scenario: 'AC' as const, showDataLabels: true }],
    reference: Number.isFinite(avg) ? [{ value: avg as number, label: `Average ${scoreLabel(avg)}` }] : undefined,
  }
})
/** The root item group is the ERP default, not a category worth repeating on every row. */
const groupLabel = (g?: string) => (!g || g === 'All Item Groups' ? NO_VALUE : tidyName(g))

const priceRangeAria = (item: PriceVarianceItem) =>
  `${item.item_name || item.item_code}: lowest ${formatCurrency(item.min_rate)}, average ${formatCurrency(item.avg_rate)}, last ${formatCurrency(item.last_rate)}, highest ${formatCurrency(item.max_rate)}`

const concentrationRowsView = computed(() => concentrationRows(riskData.value.supplier_concentration))
const spendAxisTitle = computed(() => (baseCurrency.value ? `Spend, ${baseCurrency.value}` : 'Spend'))
/** Names the comparison window for the selected range, e.g. "vs the prior 30 days". */
const priorPeriodLabel = (range: string) => {
  const preset = DEFAULT_DATE_RANGES.find(r => r.value === range)
  return preset && range !== 'all' ? `vs the prior ${preset.label.replace(/^Last /, '').toLowerCase()}` : 'vs the period before'
}
/** "Top N of M" prefixes; only when the payload total exceeds the rows shown. */
const topOfTotal = (shown: number, total: number | null | undefined, noun: string) =>
  Number.isFinite(total) && (total as number) > shown ? `Top ${shown} of ${total} ${noun}. ` : ''
const topSuppliersCount = computed(() => topOfTotal(topSupplierRows.value.length, spendData.value.supplier_count, 'suppliers'))
const categoriesCount = computed(() => topOfTotal(categoryRows.value.length, spendData.value.by_category?.length, 'categories'))

// Tables past 10 rows are capped; each has a "Show all" flag here.
const expanded = ref<Record<string, boolean>>({})
const capRows = <T,>(key: string, rows: readonly T[] | undefined, limit = 10): T[] => capRowsOf(rows, expanded.value[key], limit)
/** Month label; a window-edge or in-progress month is flagged so a low bar is not read as a drop. */
const monthLabel = (m: { period: string; partial?: boolean }) =>
  m.partial ? `${formatPeriod(m.period)} (partial)` : formatPeriod(m.period)

// Domain label helpers (non-colour)
const getRiskLabel = (score: number | null | undefined) => riskLabel(score, RISK_THRESHOLDS)

const RISK_COMPONENTS = [
  { key: 'concentration', label: 'Supplier concentration', max: 35 },
  { key: 'single_source', label: 'Single-source spend', max: 35 },
  { key: 'overdue', label: 'Overdue payables', max: 30 },
] as const

// The three components share one 0-35 scale so bar lengths compare; the tick marks each component's own cap.
const COMPONENT_SCALE = Math.max(...RISK_COMPONENTS.map(c => c.max))
const riskComponentRows = computed(() =>
  RISK_COMPONENTS.map(c => {
    const value = riskData.value.risk_components?.[c.key] ?? null
    return {
      ...c,
      value,
      pct: value == null ? null : Math.min(100, Math.max(0, (value / COMPONENT_SCALE) * 100)),
      capPct: (c.max / COMPONENT_SCALE) * 100,
    }
  }),
)
const riskScoreAria = computed(() => {
  const score = riskData.value.risk_score
  return Number.isFinite(score) ? `Procurement risk score ${scoreLabel(score)} of 100, ${getRiskLabel(score)}` : 'Procurement risk score not available'
})

const trendLabel = computed(() => {
  const dir = forecastData.value.trend_direction
  if (dir === 'up') return 'Increasing'
  if (dir === 'down') return 'Decreasing'
  return null
})
// The in-progress month is shown but excluded from the fit; count what the fit used.
const completeMonthCount = computed(() => {
  const rows = forecastData.value.historical
  return rows ? rows.filter(m => !m.partial).length : null
})

// Chart configs — ECharts cannot resolve CSS custom properties from canvas; use themeColor().

// Months at the start or end of the window with nothing in them are not drawn: a ledger that stops
// early would otherwise plot as a collapse to zero. They are named in a note instead.
const trimMonths = <T extends { period: string }>(rows: T[], value: (r: T) => number | null | undefined) =>
  trimEmptyMonths(rows, value, formatPeriod)
const trendNote = (partial: string[], dropped: string[]) =>
  [
    partial.length ? `${partial.join(', ')} incomplete, not plotted.` : '',
    dropped.length ? `No activity recorded in ${dropped.join(', ')}, not plotted.` : '',
  ].filter(Boolean).join(' ')

/**
 * Months cut from a monthly chart (incomplete, or empty at the edges) are named in numbered notes on
 * the nearest plotted month, one note per side, instead of a sentence under the chart.
 */
function edgeAnnotations(
  all: { period: string; partial?: boolean }[] | undefined,
  plotted: { period: string }[],
  series: string,
): { x: string; series: string; text: string }[] {
  if (!plotted.length) return []
  const kept = new Set(plotted.map(r => r.period))
  const cut = (all ?? []).filter(r => !kept.has(r.period))
  const first = plotted[0].period
  const last = plotted[plotted.length - 1].period
  const note = (rows: typeof cut, at: string) =>
    rows.length
      ? [{
          x: formatPeriod(at),
          series,
          text: trendNote(rows.filter(r => r.partial).map(r => formatPeriod(r.period)), rows.filter(r => !r.partial).map(r => formatPeriod(r.period))),
        }]
      : []
  return [...note(cut.filter(r => r.period < first), first), ...note(cut.filter(r => r.period > last), last)]
}

// Complete months only: the server flags a partial month (window edge or in progress) with `partial`.
interface SpendTrendRow { period: string; Spend: number }
const spendTrend = computed(() =>
  trimMonths((spendData.value.monthly_trend ?? []).filter(m => !m.partial), m => m.spend),
)
const completeTrendData = computed<SpendTrendRow[]>(() =>
  spendTrend.value.rows.map(m => ({ period: formatPeriod(m.period), Spend: m.spend })),
)
const spendTrendNote = computed(() =>
  trendNote((spendData.value.monthly_trend ?? []).filter(m => m.partial).map(m => formatPeriod(m.period)), spendTrend.value.dropped),
)

/** Average of complete months with non-zero spend; used for the attention list. */
const avgMonthlySpend = computed(() => {
  const rows = completeTrendData.value.filter(r => r.Spend > 0)
  return rows.length ? rows.reduce((s, r) => s + r.Spend, 0) / rows.length : null
})

// Monthly totals are discrete values, so they are columns (IBCS CH 2.2), actual in solid dark.
const monthlySpendConfig = computed(() => ({
  title: '',
  data: completeTrendData.value,
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: spendAxisTitle.value, yMin: 0 },
  series: [{ name: 'Spend', type: 'bar' as const, scenario: 'AC' as const, annotate: ['peak', 'latest'] as ('peak' | 'latest')[] }],
  annotations: edgeAnnotations(spendData.value.monthly_trend, spendTrend.value.rows, 'Spend'),
}))

/** Verdict sentence from real payload fields; invoices and suppliers sit in the strip, not here. */
const verdictMessage = computed(() => {
  if (!hasData.value) return null
  const spend = spendData.value.total_spend
  if (!spend) return null
  const growth = spendData.value.prior_period_growth
  const growthStr = growth != null ? `, ${growth === 0 ? 'flat' : `${growth > 0 ? 'up' : 'down'} ${formatPercent(Math.abs(growth))}`} on the prior period` : ''
  return `Spend of ${formatMoney(spend, baseCurrency.value, { compact: true })}${growthStr}.`
})
/** The verdict wears the worst severity on the page: the exception list or the on-time rating shown in the strip. */
const SEVERITY_RANK: Record<string, number> = { none: 0, low: 0, medium: 1, high: 2, critical: 3 }
const verdictSeverity = computed(() =>
  [onTimeSeverity.value as string, ...attentionItems.value.map(i => i.severity ?? 'none')]
    .reduce((worst, s) => ((SEVERITY_RANK[s] ?? 0) > (SEVERITY_RANK[worst] ?? 0) ? s : worst), 'none'),
)
const spendBrief = computed<Brief | null>(() =>
  verdictMessage.value ? { severity: verdictSeverity.value, headline: verdictMessage.value } : null,
)

/** Ranked suppliers with the running share of period spend (Pareto). Bars sit on the 0-100% share-of-total scale. */
const topSupplierRows = computed(() => {
  let cum = 0
  return (spendData.value.top_suppliers ?? []).map(s => {
    cum += s.pct_of_total ?? 0
    return { ...s, width: Math.min(100, s.pct_of_total ?? 0), cum: Math.min(100, cum) }
  })
})

/** Largest categories, bars on the same 0-100% share-of-total scale. */
const categoryRows = computed(() =>
  (spendData.value.by_category ?? []).slice(0, 6).map(c => ({ ...c, width: Math.min(100, c.pct_of_total ?? 0) })),
)

/** Dynamically ranked attention items derived from the live payload. */
const attentionItems = computed<AttentionItem[]>(() => {
  if (!hasData.value) return []
  const items: AttentionItem[] = []
  // 1. Pending POs (current state, most actionable)
  const pendingCount = purchaseData.value.pending_count ?? 0
  if (pendingCount > 0) {
    items.push({
      severity: 'medium',
      text: `${formatCount(pendingCount)} purchase orders pending`,
      consequence: `${formatCurrency(purchaseData.value.pending_value)} open value`,
      link: { label: 'View pending POs', onClick: () => drillDown.open(PROC_ENDPOINT, 'Pending purchase orders', { metric: 'pending_pos' }) },
    })
  }
  // 2. Single-source supply risk
  const ssCount = riskData.value.single_source_count ?? 0
  if (ssCount > 0) {
    items.push({
      severity: 'medium',
      text: `${formatCount(ssCount)} items rely on a single supplier`,
      consequence: `${formatCurrency(riskData.value.single_source_value)} of period spend at sole-supplier risk`,
      link: { label: 'Risk analysis', onClick: () => { tabIndex.value = RISKS_TAB_INDEX } },
    })
  }
  // 3. Last complete month >30% below period average (possible reporting lag)
  const avg = avgMonthlySpend.value
  const trendData = completeTrendData.value
  if (avg && trendData.length >= 3) {
    const last = trendData[trendData.length - 1]
    if (last.Spend < avg * 0.7) {
      const dipPct = Math.round((1 - last.Spend / avg) * 100)
      items.push({
        severity: 'none',
        text: `${last.period} spend is ${dipPct}% below the monthly average`,
        consequence: `${formatCurrency(last.Spend)} against ${formatCurrency(avg)}. Check for reporting lag.`,
      })
    }
  }
  // 4. Uncategorised spend (root-group items appear as "Uncategorised")
  const uncatRow = spendData.value.by_category?.find(c => c.category === 'Uncategorised')
  const totalSpendVal = spendData.value.category_total
  if (uncatRow?.spend && totalSpendVal && uncatRow.spend > totalSpendVal * 0.05) {
    const pct = Math.round((uncatRow.spend / totalSpendVal) * 100)
    items.push({
      severity: 'none',
      text: `${formatCurrency(uncatRow.spend)} of spend is uncategorised`,
      consequence: `${pct}% of period spend, items assigned to the root item group`,
    })
  }
  return items
})

/** Partial months are left out of every monthly chart, as in the spend chart, and named in a note. */
const completeOnly = <T extends { partial?: boolean }>(rows: T[] | undefined) => (rows ?? []).filter(m => !m.partial)
const partialNames = (rows: { period: string; partial?: boolean }[] | undefined) =>
  (rows ?? []).filter(m => m.partial).map(m => formatPeriod(m.period))
const poTrend = computed(() => trimMonths(completeOnly(purchaseData.value.monthly_trend), m => m.po_value))
const poTrendNote = computed(() => trendNote(partialNames(purchaseData.value.monthly_trend), poTrend.value.dropped))

const monthlyPOConfig = computed(() => ({
  title: '',
  data: poTrend.value.rows.map(m => ({
    period: monthLabel(m),
    'PO amount': m.po_value,
  })),
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: `PO amount${commaCur.value}`, yMin: 0 },
  series: [{ name: 'PO amount', type: 'bar' as const, scenario: 'AC' as const }],
  annotations: edgeAnnotations(purchaseData.value.monthly_trend, poTrend.value.rows, 'PO amount'),
}))

/** Actual history then forecast months, one row per month; feeds both the chart and its sr-only table. */
const historyTrim = computed(() => trimMonths(completeOnly(forecastData.value.historical), m => m.spend))
const historyNote = computed(() => trendNote(partialNames(forecastData.value.historical), historyTrim.value.dropped))
const historyChartData = computed(() => {
  const forecasts = forecastData.value.forecasts ?? []
  const rows: { period: string; Actual: number | null; Forecast: number | null }[] = historyTrim.value.rows.map(m => ({
    period: monthLabel(m),
    Actual: m.spend,
    Forecast: null,
  }))
  for (const f of forecasts) {
    rows.push({ period: formatPeriod(f.period), Actual: null, Forecast: f.predicted_spend ?? null })
  }
  return rows
})

// Actual and forecast are separate columns on one axis: AC solid, FC hatched (IBCS notation).
const historicalSpendConfig = computed(() => ({
  title: '',
  stacked: true,
  data: historyChartData.value,
  xAxis: { key: 'period', type: 'category' as const },
  yAxis: { title: spendAxisTitle.value, yMin: 0 },
  series: [
    { name: 'Actual', type: 'bar' as const, scenario: 'AC' as const },
    { name: 'Forecast', type: 'bar' as const, scenario: 'FC' as const },
  ],
  annotations: edgeAnnotations(forecastData.value.historical, historyTrim.value.rows, 'Actual'),
}))

// Shared look for keyboard-operable non-button rows (role="button" + Enter/Space in the template)
// and for text buttons inside table cells. Focus ring comes from the global :focus-visible rule.
const ROW_BUTTON_CLASS =
  'flex items-center gap-3 p-3 bg-surface-gray-1 rounded-lg cursor-pointer hover:bg-surface-gray-2 transition-colors motion-reduce:transition-none'
const LINK_BUTTON_CLASS = 'text-left text-sm font-medium text-ink-gray-9 hover:underline rounded'

// L3 evidence drill-downs. Windowed metrics carry the active date filter.
function openSupplierPOs(sup: { supplier: string; supplier_name?: string }) {
  drillDown.open(PROC_ENDPOINT, `${supplierLabel(sup)} purchase orders`, {
    metric: 'supplier_performance',
    supplier: sup.supplier,
    date_filter: dateFilter.value,
  })
}
function openSupplierInvoices(sup: { supplier: string; supplier_name?: string }) {
  drillDown.open(PROC_ENDPOINT, `${supplierLabel(sup)} Invoices`, {
    metric: 'supplier_invoices',
    supplier: sup.supplier,
    date_filter: dateFilter.value,
  })
}
function openItemPurchases(item: { item_code: string; item_name?: string }) {
  drillDown.open(PROC_ENDPOINT, `${item.item_name || item.item_code} purchases`, {
    metric: 'item_purchases',
    item_code: item.item_code,
    date_filter: dateFilter.value,
  })
}
function openOverdueInvoices() {
  drillDown.open(PROC_ENDPOINT, 'Overdue purchase invoices', { metric: 'overdue_invoices' })
}

const openDocument = (doctype: string, name: string) => {
  window.open(`/app/${doctype.toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(name)}`, '_blank', 'noopener')
}

// Chat context for AI insights: headline summary plus the section on screen, not the whole payload.
const summary = computed(() => ({
  totalSpend: spendData.value.total_spend,
  priorPeriodGrowth: spendData.value.prior_period_growth,
  supplierCount: spendData.value.supplier_count,
  avgLeadTime: supplierData.value.avg_lead_time,
  avgOnTimeRate: supplierData.value.avg_on_time_rate,
  pendingCount: purchaseData.value.pending_count,
  pendingValue: purchaseData.value.pending_value,
  riskScore: riskData.value.risk_score,
  currency: baseCurrency.value,
}))

const activeSection = computed(() => {
  switch (activeTab.value) {
    case 'suppliers': return supplierData.value
    case 'analytics': return purchaseData.value
    case 'pricing': return priceData.value
    case 'risks': return riskData.value
    case 'forecasts': return forecastData.value
    default: return spendData.value
  }
})

</script>
