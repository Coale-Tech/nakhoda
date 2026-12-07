# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Two Company + Territory narrowed users, and canary rows outside each one's scope.

Shared by `test_restricted_reader` and `test_no_global_cache`. Site tests only; a bare
interpreter never imports this for anything but its constants.

Why it commits: the intelligence reader runs on its own ibis connection, and a second
connection cannot see this test's uncommitted rows. So the fixture commits, and `destroy`
deletes everything it made (every name starts with `NKCANARY`, so a crashed run's leftovers
are swept by the next `create`). Rows are written with `db_insert`: the point is the
scoping, not Company's account/warehouse side effects, which a bare scratch site cannot
satisfy anyway.

The canary doctype is `Lead`: it carries both `company` and `territory` Link fields, so a
Company and a Territory User Permission both narrow it, and a row is visible only when it
satisfies both. Of the four leads, each user may see exactly one:

    lead(CA, TA) -> user A only        lead(CB, TA) -> nobody (wrong company for A, B's territory differs)
    lead(CA, TB) -> nobody             lead(CB, TB) -> user B only

Company and territory names share a long prefix on purpose: the two users' permission
queries then agree on their first 80+ characters, which is the length at which ibis cut
`str(expr)` and made a cache key collide.
"""

from __future__ import annotations

import frappe

PREFIX = "NKCANARY"
ROLES = ["Sales User", "Accounts User", "Desk User"]  # Lead, Customer and Sales Invoice read, no if_owner
LONG = f"{PREFIX} Reader Fixture Subsidiary Holdings Limited"

COMPANIES = {"a": f"{LONG} Alpha", "b": f"{LONG} Beta"}
TERRITORIES = {
	"a": f"{PREFIX} Long Territory Name For Reader Fixture Alpha",
	"b": f"{PREFIX} Long Territory Name For Reader Fixture Beta",
}
USERS = {"a": "nkcanary.reader.a@example.com", "b": "nkcanary.reader.b@example.com"}
DENIED_USER = "nkcanary.denied@example.com"  # no roles beyond the automatic ones

#: (company key, territory key) -> lead name
LEADS = {(c, t): f"{PREFIX}-LEAD-{c.upper()}{t.upper()}" for c in "ab" for t in "ab"}

#: A real document for the endpoints that gate on `has_permission(doctype, "write", name)`.
KNOWLEDGE_BASE = f"{PREFIX} Knowledge Base"


def in_scope(user: str) -> str:
	"""The one canary lead `user` ("a" or "b") may read."""
	return LEADS[(user, user)]


def out_of_scope(user: str) -> list[str]:
	"""The canaries `user` may not read: every lead but their own."""
	return sorted(v for k, v in LEADS.items() if k != (user, user))


def create() -> None:
	"""Create the fixture and commit it. Idempotent: leftovers are swept first."""
	destroy()
	frappe.set_user("Administrator")

	for i, key in enumerate("ab"):
		span = {"lft": 1 + 2 * i, "rgt": 2 + 2 * i, "is_group": 0}
		_raw(
			"Company",
			COMPANIES[key],
			**span,
			company_name=COMPANIES[key],
			abbr=f"NK{key.upper()}",
			default_currency="USD",
		)
		_raw("Territory", TERRITORIES[key], **span, territory_name=TERRITORIES[key])

	for (c, t), name in LEADS.items():
		_raw(
			"Lead",
			name,
			first_name=name,
			lead_name=name,
			status="Lead",
			company=COMPANIES[c],
			territory=TERRITORIES[t],
		)
	_raw("AI Knowledge Base", KNOWLEDGE_BASE, title=KNOWLEDGE_BASE)

	for key, email in USERS.items():
		_user(email, ROLES)
		for doctype, value in (("Company", COMPANIES[key]), ("Territory", TERRITORIES[key])):
			frappe.get_doc(
				doctype="User Permission", user=email, allow=doctype, for_value=value, apply_to_all_doctypes=1
			).insert(ignore_permissions=True)
	_user(DENIED_USER, [])

	frappe.db.commit()
	clear_request_memos()


def destroy() -> None:
	"""Remove everything `create` made, and commit."""
	frappe.set_user("Administrator")
	emails = [*USERS.values(), DENIED_USER]
	frappe.db.delete("User Permission", {"user": ("in", emails)})
	frappe.db.delete("Lead", {"name": ("like", f"{PREFIX}%")})
	frappe.db.delete("AI Knowledge Base", {"name": ("like", f"{PREFIX}%")})
	frappe.db.delete("Territory", {"name": ("like", f"{PREFIX}%")})
	frappe.db.delete("Company", {"name": ("like", f"{PREFIX}%")})
	for email in emails:
		if frappe.db.exists("User", email):
			frappe.delete_doc("User", email, force=True, ignore_permissions=True, delete_permanently=True)
	frappe.db.commit()
	frappe.clear_cache()
	clear_request_memos()


def clear_request_memos() -> None:
	"""Per-request memos on `frappe.local` that a test must not carry across users or fixtures."""
	for name in (
		"insights_ml_permissions",
		"nakhoda_ml_tables",
		"nakhoda_gl_ledger",
		"nakhoda_gp_line_cache",
		"nakhoda_ml_executed",
		"nakhoda_perm_hash",
	):
		setattr(frappe.local, name, None)


def _raw(doctype: str, name: str, **fields) -> None:
	doc = frappe.get_doc({"doctype": doctype, **fields})
	doc.name = name
	doc.db_insert()


def _user(email: str, roles: list[str]) -> None:
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0],
			"enabled": 1,
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"role": r} for r in roles],
		}
	)
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)


def on_a_site() -> bool:
	"""True when a Frappe site is connected (bench run-tests / console), not a bare interpreter."""
	return bool(getattr(frappe, "db", None))


def has_ibis() -> bool:
	try:
		import ibis

		return True
	except ImportError:
		return False


SKIP_REASON = (
	"needs a site: bench --site nk.localhost run-tests --app nakhoda --module nakhoda.tests.<module>"
)
