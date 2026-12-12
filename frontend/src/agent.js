import { computed, ref } from "vue";
import { useCall } from "frappe-ui";
import { fmtInt, formatCount } from "./intelligence/utils/format";

/**
 * Ask against `nakhoda.api.agent.ask` and `get_answer` (`nakhoda/ai/ask.py`): the question runs
 * on Frappe Flow, so `ask` returns `{session, run}` and this file polls `get_answer` until the
 * run settles. A verified query comes back finished, with no run to wait for. Errors are values
 * on the turn, never thrown.
 *
 * The answer carries the model's closing text, the last pipeline that ran, and that pipeline
 * re-run as the reader for the table and the chart (`nakhoda.agent.charts`). `chart` and `table`
 * are mutually exclusive, matching `Turn.vue`. `notice` is `true` when the asker's permissions
 * narrowed the result. Assumptions are part of the text, not a structured list.
 *
 * Both calls go through frappe-ui's `useCall`, which owns the request lifecycle and sends
 * `X-Frappe-CSRF-Token` / `X-Frappe-Site-Name` from `window.csrf_token`. It speaks the v2 API
 * (`/api/v2/method/...`) and unwraps its `{data: ...}` envelope.
 *
 * One `useAsk()` is one conversation: follow-up questions reuse the Flow session.
 */

let seq = 0;
function turnId() {
	seq += 1;
	return `t${Date.now()}-${seq}`;
}

function plural(n, word) {
	const count = n ?? 0;
	return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function formatMs(seconds) {
	return `${Math.round((seconds || 0) * 1000)}ms`;
}

function escapeHtml(value) {
	return String(value).replace(
		/[&<>"']/g,
		(c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
	);
}

function describeOp(op) {
	const { type, ...rest } = op;
	return Object.entries(rest)
		.map(([k, v]) => `${k}: ${JSON.stringify(v)}`)
		.join(", ");
}

/**
 * Rows the answer table renders. `ask()` is capped at 100,000 rows server-side
 * (`engine/operations.py`), and a question the pipeline answers with a bare
 * `source` operation really does come back whole: "How many sales invoices are
 * there?" on this bench returned 3,730 rows x 249 columns, and rendering all
 * 928,270 cells wedged the browser's main thread hard enough to kill the tab.
 *
 * 100 is not a new number: it is the bound this app already puts on a table
 * preview. Nothing is hidden by applying it
 * here - the metric above the table reads the payload's own `row_count` and
 * says `truncated` when the engine capped, so the true size is on screen
 * either way, and `total` lets the table say which slice it is showing.
 */
const PREVIEW_ROWS = 100;

// Years, ids and codes are numbers that are not quantities: "2,026" is wrong.
const IDENTIFIER_COLUMN = /year|fiscal|\bid\b|_id$|code|number|phone|zip|pin/i;

/** Numbers group their thousands (IBCS SI 1.2); text, and ids/years/codes, are shown as sent. */
function cellText(value, identifier) {
	if (identifier || typeof value !== "number") return String(value);
	return Number.isInteger(value) ? fmtInt(value) : formatCount(value, { decimals: 2 });
}

/**
 * `displayNames` is `nakhoda.agent.charts.semantics`' second return value -
 * Frappe's own field labels, keyed by column. A `summarize` result names its
 * columns after the expression that produced them (`grand_total`), and the
 * DocType already knows that column is called "Grand Total"; heading the table
 * with the raw name asks the reader to translate. Absent for any column the
 * semantic layer could not resolve, and absent falls back to the raw name
 * rather than guessing a prettier one.
 */
function buildTable(columns, rows, displayNames = {}) {
	const shown = rows.slice(0, PREVIEW_ROWS);
	// Numeric alignment is decided from the rendered slice: it is what a reader
	// can see line up, and scanning 100 rows costs nothing on the main thread.
	// A null is a gap in the column, not a reason to stop calling it numeric.
	const isNumericColumn = columns.map((c) => {
		const present = shown.filter((r) => r[c] !== null && r[c] !== undefined);
		return present.length > 0 && present.every((r) => typeof r[c] === "number");
	});
	return {
		columns: columns.map((c, i) => ({
			label: displayNames[c] || c,
			align: isNumericColumn[i] ? "num" : undefined,
		})),
		rows: shown.map((r) => ({
			cells: columns.map((c) => ({
				text: r[c] === null || r[c] === undefined ? "\u2014" : cellText(r[c], IDENTIFIER_COLUMN.test(c)),
			})),
		})),
		total: rows.length,
	};
}

/** The provenance panel. Needs the realised SQL, so it is absent whenever the engine reports none. */
function buildInspector(ask, ops) {
	if (!ask.sql) return undefined;
	return {
		pipeline: ops.map((op) => ({
			kind: op.type,
			origin: "model",
			expr: describeOp(op),
			editable: false,
		})),
		sql: { html: `<span>${escapeHtml(ask.sql)}</span>`, plain: ask.sql },
		sqlNote: `Compiled from ${plural(ops.length, "operation")}.`,
		scope: [
			{ label: "Model", value: ask.model || "\u2014", mono: true },
			{ label: "Execution time", value: formatMs(ask.execution_time) },
			...(ask.run ? [{ label: "Flow run", value: ask.run, mono: true }] : []),
		],
	};
}

/** Map one finished answer into the turn `Turn.vue` renders. */
function buildTurn(id, question, ask, seconds) {
	const isVerified = !!ask.verified_query;
	const columns = ask.columns || [];
	const rows = ask.rows || [];
	const ops = ask.operations || [];
	const rowCount = ask.row_count ?? rows.length;
	const chart = ask.chart;
	const hasResult = columns.length > 0;
	const elapsed = formatMs(ask.execution_time);

	const answer = {
		icon: isVerified ? "verified" : "sparkle",
		label: isVerified ? "Verified" : "Generated",
		title: isVerified ? "Matched verified query" : ask.model || "generated",
		stepCount: ops.length,
		operations: ops,
		text: ask.text || undefined,
		metric: hasResult
			? {
					value: fmtInt(rowCount),
					caption: `${plural(columns.length, "column")} \u00b7 ${elapsed}${
						ask.truncated ? " \u00b7 truncated" : ""
					}`,
				}
			: undefined,
		chart: chart ? { series: chart.series } : undefined,
		table: hasResult && !chart ? buildTable(columns, rows, ask.field_display_names || {}) : undefined,
		notice: ask.notice
			? {
					excludedCount: ask.notice.excluded_count,
					excludedAmount: ask.notice.excluded_amount,
					reason: ask.notice.reason,
				}
			: undefined,
		receipt: {
			segments: isVerified
				? [
						{ html: "Verified query" },
						{ html: `<b>${plural(rowCount, "row")}</b>` },
						{ html: `<b>${elapsed}</b>` },
					]
				: [
						{ html: ask.model ? `<b>${escapeHtml(ask.model)}</b>` : "no model" },
						{ html: `<b>${plural(ops.length, "operation")}</b>` },
						...(hasResult ? [{ html: `<b>${elapsed}</b>` }] : []),
					],
		},
		inspector: isVerified ? undefined : buildInspector(ask, ops),
	};

	return {
		id,
		kind: isVerified ? "verified" : "generated",
		question,
		trace: {
			summary: isVerified
				? `Matched a verified query \u00b7 ${plural(rowCount, "row")}`
				: `Answered by ${ask.model || "the model"}`,
			ticks: isVerified ? 0 : ops.length,
			seconds,
		},
		answer,
	};
}

const POLL_MS = 2000;
// A run is a model loop; past this the answer is probably stuck, and Flow still holds it.
const POLL_LIMIT_MS = 5 * 60 * 1000;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function useAsk() {
	// Write-style call: `immediate: false` + `submit(params)` is `useCall`'s
	// canonical shape for anything triggered by a user action.
	const startCall = useCall({
		url: "/api/v2/method/nakhoda.api.agent.ask",
		method: "POST",
		immediate: false,
	});
	const answerCall = useCall({
		url: "/api/v2/method/nakhoda.api.agent.get_answer",
		method: "POST",
		immediate: false,
	});
	const waiting = ref(false);
	let session = null;

	/** Poll until the run leaves "running". Resolves to the answer or `{status: "error"}`. */
	async function settle(run) {
		const deadline = Date.now() + POLL_LIMIT_MS;
		while (Date.now() < deadline) {
			await sleep(POLL_MS);
			const answer = await answerCall.submit({ session: run.session, run: run.run });
			if (answerCall.error) {
				return { status: "error", error: answerCall.error.message || "Request failed" };
			}
			if (!answer) return { status: "error", error: "Request failed" };
			if (answer.status !== "running") return answer;
		}
		return { status: "error", error: "The answer is taking too long. Flow still holds it." };
	}

	async function ask(question) {
		const id = turnId();
		const started = Date.now();
		waiting.value = true;
		try {
			let result = await startCall.submit({ question, session });
			if (startCall.error) {
				return { id, question, error: startCall.error.message || "Request failed" };
			}
			if (!result) return { id, question, error: "Request failed" };
			if (result.error) return { id, question, error: result.error };
			if (result.run) {
				session = result.session;
				result = await settle(result);
			}
			if (result.status === "error") return { id, question, error: result.error };
			const seconds = Number(((Date.now() - started) / 1000).toFixed(1));
			return buildTurn(id, question, result, seconds);
		} finally {
			waiting.value = false;
		}
	}

	return {
		ask,
		// One flag for the composer: the answer is not on screen until the run settles.
		pending: computed(() => waiting.value),
	};
}

/**
 * The dashboard loop (`nakhoda.api.agent.converse` -> `agent/thread.py`).
 *
 * Deliberately not folded into `useAsk`: `ask()` returns one result and its
 * audit row, while a turn here returns *what the agent did* - a step list, and
 * then exactly one of a report, a patch proposal, or a sentence. Mapping both
 * into one turn shape would mean a component branching on which fields are
 * absent, which is how the two surfaces start lying about each other.
 *
 * No second fetch. `converse` returns the steps it took, so unlike `ask` there
 * is nothing on the persisted row (`Nakhoda Thread Turn`) that the answer
 * needs and the response lacks; `get_thread_turn` exists for reading a turn
 * back later, not for rendering the one just returned.
 */
export function useConverse() {
	const call = useCall({
		url: "/api/v2/method/nakhoda.api.agent.converse",
		method: "POST",
		immediate: false,
	});

	async function converse(question, { dashboard = null, space = null } = {}) {
		const id = turnId();
		const result = await call.submit({ question, dashboard, space });
		if (call.error) {
			return { id, question, error: call.error.message || "Request failed" };
		}
		if (!result) {
			return { id, question, error: "Request failed" };
		}
		return {
			id,
			question,
			threadTurn: result.thread_turn,
			// `steps` is always present, including on a failed turn: the work
			// the loop did before it gave up is the only account of why.
			steps: result.steps || [],
			report: result.report,
			patch: result.patch,
			error: result.error,
		};
	}

	return { converse, pending: computed(() => call.loading) };
}
