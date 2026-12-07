# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Copy the Coale fork's `Insights Settings` values into `Nakhoda Intelligence Settings`.

Both are Singles, so there is no table to read: plain values live in `tabSingles`
and Password fields in `__Auth` (`tabSingles` only holds a mask for them, so a
plain copy would carry `*****` and lose the secret). The field list is the
destination's own meta, so it cannot drift from `nakhoda_intelligence_settings.json`.

Rules:

- A plain field is copied only while the destination is empty or still at its field
  default (Frappe writes those rows when the Single is created); a Password field only
  while the destination has no `__Auth` secret. A value an admin changed is never
  overwritten, and a second run copies nothing.
- A missing `Insights Settings` or `Nakhoda Intelligence Settings` DocType is a
  no-op, not an error: stock Insights without the fork has nothing to copy.
- `Insights Territory Geo Map` rows (a child table of the old single) are
  re-parented to the new single, only while the new single has none.

`bench install-app` marks patches done without running them, so `after_install`
calls `copy_settings()` directly.
"""

import frappe
from frappe.model import no_value_fields
from frappe.utils.password import get_decrypted_password, set_encrypted_password

SOURCE = "Insights Settings"
TARGET = "Nakhoda Intelligence Settings"
GEO_MAP = "Insights Territory Geo Map"
GEO_FIELD = "territory_geo_mapping"


def execute() -> None:
	copy_settings()


def copy_settings() -> int:
	"""Copy untouched fields across; return how many values were written."""
	if not (frappe.db.exists("DocType", SOURCE) and frappe.db.exists("DocType", TARGET)):
		return 0

	source = frappe.db.get_singles_dict(SOURCE)
	target = frappe.db.get_singles_dict(TARGET)
	copied = 0

	for df in frappe.get_meta(TARGET).fields:
		if df.fieldtype in no_value_fields or df.fieldtype == "Table":
			continue
		name = df.fieldname
		if df.fieldtype == "Password":
			secret = get_decrypted_password(SOURCE, SOURCE, name, raise_exception=False)
			if secret and not get_decrypted_password(TARGET, TARGET, name, raise_exception=False):
				set_encrypted_password(TARGET, TARGET, secret, name)
				# Frappe keeps a mask in tabSingles for a saved Password; truthiness checks read it.
				frappe.db.set_single_value(TARGET, name, "*" * len(secret), update_modified=False)
				copied += 1
		elif name in source and source[name] != target.get(name) and _untouched(target.get(name), df):
			frappe.db.set_single_value(TARGET, name, source[name], update_modified=False)
			copied += 1

	return copied + _reparent_geo_rows()


def _untouched(value, df) -> bool:
	"""Frappe writes a row (the field default, or NULL) for every field when a Single is created,
	so "no row" never holds: empty or still at its default is what "never saved by an admin" looks like."""
	return value in (None, "") or (df.default is not None and str(value) == str(df.default))


def _reparent_geo_rows() -> int:
	if not frappe.db.table_exists(GEO_MAP):
		return 0

	table = frappe.qb.DocType(GEO_MAP)

	def names(parent: str) -> list[str]:
		return (
			frappe.qb.from_(table)
			.select(table.name)
			.where((table.parent == parent) & (table.parenttype == parent) & (table.parentfield == GEO_FIELD))
			.run(pluck="name")
		)

	if names(TARGET):
		return 0
	rows = names(SOURCE)
	for row in rows:
		frappe.db.set_value(
			GEO_MAP,
			row,
			{"parent": TARGET, "parenttype": TARGET},
			update_modified=False,
		)
	return len(rows)
