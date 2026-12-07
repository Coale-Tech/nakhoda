import { toast } from 'frappe-ui'

export type ToastVariant = 'success' | 'error' | 'warning' | 'info'
type ToastOptions = {
	title?: string
	message?: string
	variant: ToastVariant
	duration?: number
}

/**
 * Same call shape the dashboards were written against, delegated to frappe-ui's
 * imperative `toast` (rendered by the shell's `FrappeUIProvider`). With only a
 * message the heading is the variant name, as before.
 */
export function createToast({ title, message, variant, duration }: ToastOptions) {
	const heading = title || variant.charAt(0).toUpperCase() + variant.slice(1)
	toast[variant](heading, { description: message, duration: duration || 5000 })
}

export function createInfoToast(message: string) {
	createToast({ message, variant: 'info' })
}
export function createSuccessToast(message: string) {
	createToast({ message, variant: 'success' })
}
