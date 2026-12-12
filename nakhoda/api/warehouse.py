# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Query engine controls on the Settings page: which database the intelligence dashboards
read, how old a DuckDB copy may be, and a rebuild on demand.

The same two fields are on the `Nakhoda Intelligence Settings` Desk form. Read needs read
permission on that single, every change and the rebuild need write.
"""

from __future__ import annotations

from typing import Any

import frappe
from frappe import _
from frappe.utils import cint

from nakhoda.intelligence import warehouse

SETTINGS = warehouse.SETTINGS
ENGINES = ("MariaDB", "DuckDB")


@frappe.whitelist()
def status() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "read", throw=True)
	return warehouse.status()


@frappe.whitelist(methods=["POST"])
def save(query_engine: str, max_age_hours: int) -> dict[str, Any]:
	"""Store the engine and the copy's maximum age. Choosing DuckDB with no usable copy starts a
	rebuild, otherwise the dashboards would stay on MariaDB until the next midnight run."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	if query_engine not in ENGINES:
		frappe.throw(_("Query engine must be MariaDB or DuckDB."))
	hours = cint(max_age_hours)
	if hours < 1:
		frappe.throw(_("Maximum copy age must be at least 1 hour."))

	frappe.db.set_single_value(SETTINGS, {"query_engine": query_engine, "warehouse_max_age_hours": hours})
	# `active_path` and the dashboard cache key are decided once per request; drop that decision.
	frappe.local.nakhoda_warehouse = None
	if query_engine == "DuckDB" and not warehouse.active_path():
		warehouse.enqueue_sync()
	return warehouse.status()


@frappe.whitelist(methods=["POST"])
def rebuild() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "write", throw=True)
	if not warehouse.enabled():
		frappe.throw(_("Select DuckDB as the query engine before rebuilding."))
	warehouse.enqueue_sync()
	return {**warehouse.status(), "building": True}
