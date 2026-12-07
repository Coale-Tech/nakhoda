# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The one execution seam for a Nakhoda pipeline (SPEC P3, ADR 0001).

Every caller that used to compile a pipeline against a data-source
connector (`api.run`, verified queries, the agent, dashboard and template
panels) now comes through `run_pipeline`:

1. `validate_pipeline` - the closed grammar is checked first, so the agent can
   never reach Insights' wider expression language (SPEC "Controller / hook
   behaviour").
2. `insights_bridge.translate` - the validated SQL-compilable prefix becomes
   Insights operations. Translation is the bridge's job; this module never
   names an `insights` module.
3. `insights_bridge.run` - stock Insights builds and executes it as the session
   user, so row and table permissions are Insights' own (D5: a refused table
   raises `NotPermitted`, never an empty frame).
4. A trailing ML operation, which cannot be SQL, is applied to that frame by
   `engine.ml.apply`, over the same row cap.

The answer is a plain dict because the whitelisted endpoints and the agent
return it unchanged. `notice` is the D6-B "may be narrowed by your permissions"
marker: no count, no second run. `sql` is `None`: stock Insights compiles the
statement inside `Insights Query v3.build` and the bridge does not return it.
"""

from __future__ import annotations

import time
from typing import Any

import frappe

from nakhoda import insights_bridge
from nakhoda.engine.errors import GrammarError
from nakhoda.engine.operations import split_pipeline, validate_pipeline

#: Stock Insights' own name for the site database.
SITE_SOURCE = "Site DB"

#: Used only when `Nakhoda Settings.max_rows` was never written.
DEFAULT_MAX_ROWS = 100_000


def default_source() -> str:
	"""The data source a question runs against when none is named."""
	return SITE_SOURCE


def row_cap(limit: int | None = None) -> int:
	settings = frappe.get_cached_doc("Nakhoda Settings")
	return int(limit or settings.max_rows or DEFAULT_MAX_ROWS)


def run_pipeline(operations: Any, data_source: str | None = None, limit: int | None = None) -> dict[str, Any]:
	"""Run a closed-grammar pipeline as the session user.

	`operations` is the list, or its JSON text. A grammar refusal - from
	validation or from translation - is a `frappe.ValidationError`:
	`agent.manager._try_tier` reads that as "the model answered badly" and
	escalates. A permission refusal is Insights' `NotPermitted`, untouched.
	"""
	user = str(frappe.session.user)
	cap = row_cap(limit)
	try:
		ops = validate_pipeline(frappe.parse_json(operations) if isinstance(operations, str) else operations)
		prefix, ml_op = split_pipeline(ops)
		translated = insights_bridge.translate(prefix, data_source or default_source())
	except GrammarError as exc:
		# `frappe.throw` raises but is not typed `NoReturn`.
		frappe.throw(str(exc), title=frappe._("Invalid pipeline"))
		raise frappe.ValidationError from exc

	started = time.monotonic()
	frame, scope = insights_bridge.run(translated, user, cap)
	if ml_op is not None:
		from nakhoda.engine import ml

		frame = ml.apply(ml_op, frame)
	elapsed = time.monotonic() - started

	narrowed = bool(scope.get("narrowed_by_permissions")) or insights_bridge.narrowed(translated, user)
	return {
		"columns": list(frame.columns),
		"rows": frame.to_dict(orient="records"),
		"row_count": len(frame),
		"truncated": len(frame) >= cap,
		"execution_time": elapsed,
		"sql": None,
		"ml_operation": ml_op,
		"notice": {"narrowed": True} if narrowed else None,
	}
