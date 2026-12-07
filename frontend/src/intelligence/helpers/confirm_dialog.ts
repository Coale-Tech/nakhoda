import { dialog } from 'frappe-ui'

type Theme = 'yellow' | 'blue' | 'red' | 'green'

/**
 * Same call shape the dashboards were written against, delegated to frappe-ui's
 * imperative `dialog.confirm` (rendered by the shell's `FrappeUIProvider`).
 * Rejecting from `onSuccess` shows the error inline and keeps the dialog open.
 */
export function confirmDialog({
	title = 'Untitled',
	message = '',
	primaryActionLabel = 'Confirm',
	theme,
	onSuccess = (_ctx: { hide: () => void }) => {},
}: {
	title?: string
	message?: string
	primaryActionLabel?: string
	theme?: Theme
	onSuccess?: (ctx: { hide: () => void }) => unknown
}) {
	dialog.confirm({
		title,
		message,
		confirmLabel: primaryActionLabel,
		theme,
		onConfirm: async ({ close }) => {
			await onSuccess({ hide: close })
		},
	})
}
