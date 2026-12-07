# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""The whitelisted surface.

Every endpoint here runs as `frappe.session.user` through `engine.run`, which
hands the pipeline to stock Insights via `insights_bridge`. The answer is
therefore bounded by what Insights itself would show that user: a table the user
may not read raises `NotPermitted` (SPEC D5), and rows are narrowed by Insights'
own permission scope. That is checked, not asserted: `tests/test_api.py`.

`run` accepts a pipeline straight from the caller, which is worth being explicit
about because it looks like the dangerous kind of endpoint and is not. The
grammar is closed: a pipeline is seven operations over a fixed function
registry. There is no `sql` operation, no `code` operation and no expression
escape - Insights has all three (`ibis_utils.py`, `exec_with_return`), which is
why its equivalent surface needs a trusted caller. Anything unrecognised is
rejected before translation, by name, with the admitted list.

An endpoint that is safe for a human is therefore safe for a model, which is the
property phase 4 is built on.
"""

from __future__ import annotations

from typing import Any

import frappe

from nakhoda.engine import run as engine_run
from nakhoda.engine.operations import validate_pipeline


@frappe.whitelist()
def execute_verified(query: str, limit: int | None = None) -> dict[str, Any]:
	"""Run a `Nakhoda Verified Query` as the current user.

	Its response always carries `source: "verified"` plus the question it
	answers and who approved it; it is refused unless the document is submitted
	(Gate A, `nakhoda_verified_query.py`).
	"""
	doc = frappe.get_doc("Nakhoda Verified Query", query)
	doc.check_permission("read")
	return doc.execute(limit=int(limit) if limit else None)


@frappe.whitelist()
def run(operations: Any, data_source: str | None = None, limit: int | None = None) -> dict[str, Any]:
	"""Run a pipeline that was never stored.

	The caller supplies the operations; the boundary is unchanged.
	"""
	return engine_run.run_pipeline(operations, data_source, int(limit) if limit else None)


@frappe.whitelist()
def validate(operations: Any) -> dict[str, Any]:
	"""Check a pipeline's structure without running it.

	Returns the refusal instead of raising it: this exists so an editor - or a
	model correcting itself - can see what is wrong before spending a query.
	"""
	try:
		validate_pipeline(frappe.parse_json(operations))
	except (ValueError, TypeError) as exc:
		return {"valid": False, "error": str(exc)}
	return {"valid": True, "error": None}


@frappe.whitelist()
def default_source() -> str:
	"""The data source a question runs against when none is named."""
	return engine_run.default_source()
