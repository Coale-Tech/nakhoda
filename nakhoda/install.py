# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Install-time guards. Nakhoda runs on stock Frappe Insights (ADR 0001, D3)."""

import frappe
from frappe import _

# Insights >=3.50,<4: the range whose `not_permitted` / `user_permissions` API the bridge relies on.
INSIGHTS_MIN = (3, 50)
INSIGHTS_MAX_EXCLUSIVE = (4, 0)


def _version_tuple(version: str) -> tuple[int, int]:
	major, minor, *_rest = (version.split("-")[0] + ".0.0").split(".")
	return int(major), int(minor)


# Frappe Flow, which runs the executive-report schedule, first shipped in 16.60.
FRAPPE_MIN = (16, 60)


def check_frappe_version(installed: str | None = None) -> None:
	"""Raise unless Frappe is 16.60 or newer (Flow's minimum)."""
	installed = installed or frappe.__version__
	if _version_tuple(installed) < FRAPPE_MIN:
		frappe.throw(_("Nakhoda needs Frappe 16.60 or newer (Frappe Flow); found {0}.").format(installed))


def check_insights_version(installed: str | None = None) -> None:
	"""Raise unless Insights is present and inside the supported range.

	It must throw: `before_install` returning False aborts the install silently.
	Insights is already installed when this runs (`required_apps`), which is documented, not hidden.
	"""
	if installed is None:
		# The app's own `__version__`, not pip metadata: a checkout switched to another release keeps the old dist-info.
		try:
			from nakhoda.insights_bridge import installed_version

			installed = installed_version()
		except ImportError:
			frappe.throw(_("Nakhoda needs Frappe Insights 3.50 or newer 3.x; it is not installed."))
	if not INSIGHTS_MIN <= _version_tuple(installed) < INSIGHTS_MAX_EXCLUSIVE:
		frappe.throw(_("Nakhoda supports Frappe Insights >=3.50,<4; found {0}.").format(installed))


def after_install() -> None:
	"""A site converted from the Coale fork carries its settings across once."""
	from nakhoda.patches.v1_1.copy_insights_settings import copy_settings

	copy_settings()


LEGACY_V2_CHECK = "insights.patches.check_legacy_v2_data_before_upgrade"


def mark_legacy_v2_check_done() -> None:
	"""`before_migrate`: stock's v2 upgrade guard counts `tabInsights Query`, which a site that
	never ran Insights v2 (the Coale fork's 3.2 lineage) does not have, so the cutover migrate
	dies with ProgrammingError 1146. No v2 table means no v2 data for the guard to protect:
	record the guard as run. A site that has the table still runs the real check."""
	if "insights" not in frappe.get_installed_apps() or frappe.db.table_exists("Insights Query"):
		return

	from frappe.modules.patch_handler import PatchType, get_patches_from_app, update_patch_log

	log = frappe.qb.DocType("Patch Log")
	done = set(frappe.qb.from_(log).select(log.patch).run(pluck="patch"))
	for patch in get_patches_from_app("insights", PatchType.pre_model_sync):
		if patch.startswith(LEGACY_V2_CHECK) and patch not in done:
			update_patch_log(patch)
