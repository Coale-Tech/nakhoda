# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Delete the DocType records of the nine workbook-family DocTypes stock Insights owns.

Their folders left the app (SPEC P3), so `migrate` no longer syncs them, but a site
that ever had them keeps the `DocType` rows and `tab*` tables. Nakhoda is installed
nowhere with data in them (SPEC assumption 2), so nothing is migrated: the records
are dropped, the child table first.

Only a record whose module is `Nakhoda` is touched, so a same-named DocType from
another app is never deleted. Absent records are skipped, which makes a second run
(or a fresh site) a no-op.
"""

import frappe

MODULE = "Nakhoda"

#: Child table first: `Nakhoda Dashboard Chart` belongs to `Nakhoda Dashboard`.
STRIPPED = (
	"Nakhoda Dashboard Chart",
	"Nakhoda Table Import Log",
	"Nakhoda Chart",
	"Nakhoda Dashboard",
	"Nakhoda Query",
	"Nakhoda Workbook",
	"Nakhoda Folder",
	"Nakhoda Table",
	"Nakhoda Data Source",
)


def execute() -> None:
	present = [n for n in STRIPPED if frappe.db.get_value("DocType", n, "module") == MODULE]
	# `delete_doc` removes the DocType record, not the `tab*` table: rows would be orphaned silently.
	with_rows = [n for n in present if frappe.db.table_exists(n) and frappe.db.count(n)]
	if with_rows:
		frappe.throw(f"Refusing to strip DocTypes that hold rows (SPEC assumption 2): {', '.join(with_rows)}")
	for name in present:
		frappe.delete_doc("DocType", name, force=True, ignore_missing=True)
	frappe.clear_cache()
