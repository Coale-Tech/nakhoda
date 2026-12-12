<script setup lang="ts">
import { Button, FormControl, call } from 'frappe-ui'
import { apiCall } from '../helpers/api'
import { Loader2, Send } from 'lucide-vue-next'
import { ref, onMounted, nextTick } from 'vue'
import { createToast } from '../helpers/toasts'
import { formatDateTime } from '../utils/format'
import IntelligenceDashboardShell from '../components/IntelligenceDashboardShell.vue'
import SectionHeader from '../components/SectionHeader.vue'
import StatusDot from '../components/StatusDot.vue'

interface Message {
	type: 'user' | 'ai'
	content: string
	metadata?: {
		model_used?: string
		processing_time?: number
		cached?: boolean
		generated_at?: string
		source?: string
		module?: string
	}
	timestamp: Date
}

interface ModuleInsight {
	name: string
	title: string
	description: string
}

const messages = ref<Message[]>([])
const currentQuestion = ref('')
const selectedComplexity = ref('simple')
const isLoading = ref(false)
const chatContainer = ref<HTMLElement | null>(null)

const suggestions = [
	'What were our top selling items last month?',
	'Show me customer payment trends',
	'Which suppliers have the best performance?',
	'What is our inventory turnover rate?',
	'How is our cash flow looking?'
]

const erpNextModules: ModuleInsight[] = [
	{ name: 'financial', title: 'Finance', description: 'Revenue, expenses, cash flow' },
	{ name: 'sales', title: 'Sales', description: 'Customer trends, sales performance' },
	{ name: 'procurement', title: 'Procurement', description: 'Supplier performance, costs' },
	{ name: 'inventory', title: 'Inventory', description: 'Stock levels, turnover rates' },
	{ name: 'production', title: 'Manufacturing', description: 'Efficiency, resource planning' },
	{ name: 'customer', title: 'Customers', description: 'Lead conversion, customer journey' },
]

const recentInsights = ref<{id: string, title: string, time: string}[]>([])

function scrollToBottom() {
	nextTick(() => {
		if (chatContainer.value) {
			chatContainer.value.scrollTop = chatContainer.value.scrollHeight
		}
	})
}

async function askQuestion(question: string) {
	if (!question || !question.trim()) return
	
	messages.value.push({
		type: 'user',
		content: question,
		timestamp: new Date()
	})
	
	currentQuestion.value = ''
	isLoading.value = true
	scrollToBottom()
	
	try {
		const response = await apiCall<any>('nakhoda.api.intelligence.ai_insights.get_ai_insights', {
			query: question,
			complexity: selectedComplexity.value
		})
		
		messages.value.push({
			type: 'ai',
			content: response.response?.content || response.error || 'I received your question but couldn\'t generate a response.',
			metadata: {
				model_used: response.model_used,
				processing_time: response.processing_time,
				cached: response.cached,
				generated_at: response.generated_at,
				source: 'model answer to your question, figures are not linked to records'
			},
			timestamp: new Date()
		})
	} catch (error: any) {
		messages.value.push({
			type: 'ai',
			content: error.message || 'Sorry, I\'m having trouble connecting to the AI service. Please try again.',
			timestamp: new Date()
		})
	}
	
	isLoading.value = false
	scrollToBottom()
}

async function getBIInsights(module: string) {
	isLoading.value = true
	
	try {
		const response = await call('nakhoda.api.intelligence.analytics.get_dashboard', {
			dashboard_type: module
		})
		
		if (response?.ai_insights?.insights) {
			const moduleInfo = erpNextModules.find(m => m.name === module)
			messages.value.push({
				type: 'ai',
				content: `**${moduleInfo?.title || module}:**\n\n${response.ai_insights.insights}`,
				metadata: {
					module: module,
					model_used: response.ai_insights.model_used,
					source: `Nakhoda ${moduleInfo?.title || module} dashboard data`
				},
				timestamp: new Date()
			})
			
			recentInsights.value.unshift({
				id: Date.now().toString(),
				title: moduleInfo?.title || module,
				time: formatDateTime(new Date().toISOString())
			})
			if (recentInsights.value.length > 5) {
				recentInsights.value.pop()
			}
		} else {
			const ai = response?.ai_insights
			messages.value.push({
				type: 'ai',
				content: ai?.error ? `Error getting ${module} insights: ${ai.error}` : (ai?.message || 'No insights were returned.'),
				timestamp: new Date()
			})
		}
	} catch (error: any) {
		messages.value.push({
			type: 'ai',
			content: `Error: ${error.message || 'Failed to get insights'}`,
			timestamp: new Date()
		})
	}
	
	isLoading.value = false
	scrollToBottom()
}

function handleEnter(event: KeyboardEvent) {
	if (!event.shiftKey) {
		event.preventDefault()
		askQuestion(currentQuestion.value)
	}
}

function formatContent(content: string) {
	// Model output goes into v-html: escape first, then apply the simple markdown-like formatting.
	return content
		.replace(/&/g, '&amp;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;')
		.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
		.replace(/\n/g, '<br>')
}

function clearChat() {
	messages.value = []
}

// null = the caller may not read the AI status (System Manager only): show no badge rather than "not configured".
const aiOnline = ref<boolean | null>(null)

onMounted(async () => {
	document.title = 'AI Insights | Insights'
	try {
		const s = await call('nakhoda.api.ai_settings.get_ai_status')
		aiOnline.value = !!(s?.enabled && s?.configured)
	} catch {
		aiOnline.value = null
	}
})
</script>

<template>
	<IntelligenceDashboardShell
		title="AI insights"
		measure="Questions and answers on your business data"
		:has-data="true"
		subject="AI insights"
	>
		<template #actions>
			<StatusDot
				v-if="aiOnline !== null"
				:severity="aiOnline ? 'none' : 'medium'"
				:label="aiOnline ? 'AI online' : 'AI not configured'"
				class="text-sm"
			/>
			<Button v-if="messages.length > 0" variant="subtle" @click="clearChat">
				Clear chat
			</Button>
		</template>

		<div class="flex flex-col lg:flex-row lg:items-start">
			<div class="flex min-w-0 flex-1 flex-col">
				<div ref="chatContainer" class="h-[60vh] min-h-[20rem] space-y-4 overflow-y-auto p-4 md:p-6" aria-live="polite">
					<div v-if="messages.length === 0" class="py-12 text-center">
						<h2 class="mb-2 text-lg font-medium text-ink-gray-9">Ask about your business data</h2>
						<p class="mb-6 text-ink-gray-7">Try one of these, or type your own question.</p>
						<div class="mx-auto flex max-w-2xl flex-wrap justify-center gap-2">
							<button
								v-for="suggestion in suggestions"
								:key="suggestion"
								type="button"
								@click="askQuestion(suggestion)"
								class="rounded-md bg-surface-gray-2 px-3 py-2 text-sm text-ink-gray-8 transition-colors hover:bg-surface-gray-3 motion-reduce:transition-none"
							>
								{{ suggestion }}
							</button>
						</div>
					</div>

					<div
						v-for="(message, index) in messages"
						:key="index"
						class="flex"
						:class="message.type === 'user' ? 'justify-end' : 'justify-start'"
					>
						<div
							class="max-w-3xl rounded-lg px-4 py-3"
							:class="message.type === 'user'
								? 'bg-accent text-ink-white'
								: 'bg-surface-gray-2 text-ink-gray-9'"
						>
							<div v-if="message.type === 'ai'" class="prose prose-sm max-w-none">
								<div v-html="formatContent(message.content)"></div>
								<div v-if="message.metadata" class="tnum mt-3 space-y-0.5 border-t border-outline-gray-1 pt-2 text-xs text-ink-gray-7">
									<p v-if="message.metadata.source">Source: {{ message.metadata.source }}.</p>
									<p>
										Generated {{ formatDateTime(message.metadata.generated_at ?? message.timestamp.toISOString()) }}.
										<template v-if="message.metadata.model_used"> Model {{ message.metadata.model_used }}.</template>
										<template v-if="message.metadata.processing_time"> Took {{ message.metadata.processing_time }} s.</template>
										<template v-if="message.metadata.cached"> Cached answer.</template>
									</p>
								</div>
							</div>
							<div v-else>{{ message.content }}</div>
						</div>
					</div>

					<div v-if="isLoading" class="flex justify-start">
						<div role="status" class="max-w-3xl rounded-lg bg-surface-gray-2 px-4 py-3">
							<div class="flex items-center gap-2">
								<Loader2 class="h-4 w-4 animate-spin text-ink-gray-7 motion-reduce:animate-none" aria-hidden="true" />
								<span class="text-ink-gray-7">Thinking</span>
							</div>
						</div>
					</div>
				</div>

				<div class="border-t border-outline-gray-1 p-4">
					<div class="flex flex-col gap-3 sm:flex-row">
						<div class="flex-1">
							<FormControl
								type="textarea"
								variant="outline"
								v-model="currentQuestion"
								@keydown.enter="handleEnter"
								placeholder="Ask a question about your business data"
								:rows="2"
							/>
						</div>
						<div class="flex gap-2 sm:flex-col">
							<Button
								variant="solid"
								theme="gray"
								@click="askQuestion(currentQuestion)"
								:disabled="!currentQuestion.trim() || isLoading"
							>
								<template #prefix>
									<Send class="h-4 w-4" />
								</template>
								Send
							</Button>
							<FormControl
								v-model="selectedComplexity"
								type="select"
								size="sm"
								:options="[
									{ label: 'Simple', value: 'simple' },
									{ label: 'Medium', value: 'medium' },
									{ label: 'Complex', value: 'complex' },
								]"
							/>
						</div>
					</div>
				</div>
			</div>

			<aside class="border-t border-outline-gray-1 bg-surface-gray-1 p-4 lg:w-80 lg:shrink-0 lg:border-l lg:border-t-0">
				<SectionHeader title="Shortcuts" variant="caption" :level="2" class="mb-3" />

				<div class="space-y-3">
					<button
						v-for="module in erpNextModules"
						:key="module.name"
						type="button"
						class="flex w-full items-center gap-3 rounded border border-outline-gray-1 bg-surface-white p-3 text-left transition-colors hover:bg-surface-gray-1 motion-reduce:transition-none"
						@click="getBIInsights(module.name)"
					>
						<span class="min-w-0">
							<span class="block text-sm font-medium text-ink-gray-9">{{ module.title }}</span>
							<span class="block text-sm text-ink-gray-7">{{ module.description }}</span>
						</span>
					</button>
				</div>

				<div v-if="recentInsights.length > 0" class="mt-6">
					<SectionHeader title="Recent" variant="caption" :level="2" class="mb-3" />
					<div class="space-y-2">
						<div
							v-for="insight in recentInsights"
							:key="insight.id"
							class="rounded border border-outline-gray-1 bg-surface-white p-3 text-sm"
						>
							<p class="font-medium text-ink-gray-9">{{ insight.title }}</p>
							<p class="tnum text-sm text-ink-gray-7">{{ insight.time }}</p>
						</div>
					</div>
				</div>
			</aside>
		</div>
	</IntelligenceDashboardShell>
</template>

<style scoped>
.prose strong {
	font-weight: 600;
}
</style>
