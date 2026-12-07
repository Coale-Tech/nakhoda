/**
 * Routes for the ported Coale intelligence dashboards.
 *
 * Paths are the fork's own and deliberately unchanged: the pages push literal
 * paths (`/executive-reports`, `/${target}-intelligence`, `/customer/:id`) and
 * the search backend returns `navigation_url` values in the same shape, so
 * renaming a path here would silently break those links. None collide with
 * Nakhoda's `/`, `/dashboards` or `/dashboards/:name`.
 *
 * The route `name`s are the keys of `helpers/dashboards.ts`
 * (`INTELLIGENCE_DASHBOARDS[].route`) and of the sidebar and keep-alive lists.
 */
export const intelligenceRoutes = [
	{ path: "/executive-dashboard", name: "ExecutiveDashboard", component: () => import("./pages/ExecutiveDashboard.vue") },
	{ path: "/revenue-customers-intelligence", name: "RevenueCustomerIntelligence", component: () => import("./pages/RevenueCustomerIntelligence.vue") },
	// Legacy paths: Sales and Customer Intelligence were merged into one dashboard.
	{ path: "/customer-intelligence", redirect: "/revenue-customers-intelligence" },
	{ path: "/customer-360", redirect: "/revenue-customers-intelligence" },
	{ path: "/sales-intelligence", redirect: "/revenue-customers-intelligence" },
	{ path: "/customer/:customerId", name: "CustomerDetail", component: () => import("./pages/CustomerDetail.vue"), props: true },
	{ path: "/inventory-intelligence", name: "InventoryIntelligence", component: () => import("./pages/InventoryIntelligence.vue") },
	{ path: "/procurement-intelligence", name: "ProcurementIntelligence", component: () => import("./pages/ProcurementIntelligence.vue") },
	{ path: "/price-intelligence", name: "PriceIntelligence", component: () => import("./pages/PriceIntelligence.vue") },
	{ path: "/financial-intelligence", name: "FinancialIntelligence", component: () => import("./pages/FinancialIntelligence.vue") },
	{ path: "/risk-intelligence", name: "RiskIntelligence", component: () => import("./pages/RiskIntelligence.vue") },
	{ path: "/machine-learning", name: "MachineLearning", component: () => import("./pages/MachineLearning.vue") },
	{ path: "/tax-intelligence", name: "TaxIntelligence", component: () => import("./pages/TaxIntelligence.vue") },
	// Strategic finance and budget variance are tabs of the Finance dashboard.
	{ path: "/strategic-finance-intelligence", redirect: "/financial-intelligence" },
	{ path: "/budget-variance-intelligence", redirect: "/financial-intelligence" },
	{ path: "/manufacturing-intelligence", name: "ManufacturingIntelligence", component: () => import("./pages/ManufacturingIntelligence.vue") },
	{ path: "/marketing-crm-intelligence", name: "MarketingCRMIntelligence", component: () => import("./pages/MarketingCRMIntelligence.vue") },
	{ path: "/hr-intelligence", name: "HRIntelligence", component: () => import("./pages/HRIntelligence.vue") },
	{ path: "/esg-intelligence", name: "ESGIntelligence", component: () => import("./pages/ESGIntelligence.vue") },
	{ path: "/board-presentation", name: "BoardPresentationMode", component: () => import("./pages/BoardPresentationMode.vue") },
	{ path: "/executive-reports", name: "ExecutiveReports", component: () => import("./pages/ExecutiveReports.vue") },
	{ path: "/search", name: "CrossDashboardSearch", component: () => import("./pages/CrossDashboardSearch.vue") },
	{ path: "/ai-insights", name: "AIInsights", component: () => import("./pages/AIInsights.vue") },
];
