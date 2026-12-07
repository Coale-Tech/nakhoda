# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt

"""Write subscription tokens to the Password fields of Nakhoda Intelligence Settings.

The Kimi and ChatGPT device flows mint one credential per *site*, not per user: it lives in
Password fields of the `Nakhoda Intelligence Settings` single and every user's AI call
bills against it. The fork stored it with `frappe.db.set_single_value`, which writes the
plain token into `tabSingles` and never touches the encrypted `__Auth` table that
`Document.get_password` reads. Here the value goes through Frappe's own password store
(`set_encrypted_password`) and `tabSingles` keeps a mask, which is what `Document.save`
does for a Password field. `get_password` then returns the decrypted token from `__Auth`.

Callers are the two `*_auth` modules; the endpoints that reach them check write permission
on the settings first (`nakhoda.api.ai_settings`).
"""

import frappe
from frappe.utils.password import remove_encrypted_password, set_encrypted_password

SETTINGS = "Nakhoda Intelligence Settings"
MASK = "********"


def store_password(fieldname: str, value: str, doctype: str = SETTINGS) -> None:
	"""Encrypt `value` into `__Auth` and leave the mask in the single's own column."""
	set_encrypted_password(doctype, doctype, value, fieldname)
	frappe.db.set_single_value(doctype, fieldname, MASK)


def clear_password(fieldname: str, doctype: str = SETTINGS) -> None:
	"""Forget a stored Password field in both places."""
	remove_encrypted_password(doctype, doctype, fieldname)
	frappe.db.set_single_value(doctype, fieldname, "")
