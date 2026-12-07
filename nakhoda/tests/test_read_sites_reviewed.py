# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Every direct database read in the intelligence code has been reviewed.

SPEC test table, `test_read_sites_reviewed`. Reads through `ibis_source.t()` carry the
caller's row and column permissions. Reads through `frappe.qb`, `frappe.db.get_value`
and friends do not, so each one has to be argued for in `docs/path2.md`, keyed by
**module + function qualname + doctype read**. The line number in the ledger is a hint
only: nothing here compares it, so an unrelated edit above a site does not fail the test.

Also here: `frappe.get_all` is banned in this code, and the stock Insights v3 doctype
names and `Insights Settings` are named only by the bridge and the migration patch.

Tree-shape check, bare interpreter. `nakhoda/api/intelligence` may not exist yet; a
missing directory scans as empty.
"""

from __future__ import annotations

import ast
import re
import unittest
from collections.abc import Iterable
from pathlib import Path

from nakhoda.tests import source_scan as scan

LEDGER = scan.REPO / "docs" / "path2.md"

#: Callees whose first argument is the doctype being read (non-literal -> `*`).
DOCTYPE_READS = {
	"frappe.qb.DocType",
	"frappe.qb.Schema",
	"frappe.db.get_value",
	"frappe.db.get_values",
	"frappe.db.get_single_value",
	"frappe.db.count",
	"frappe.db.exists",
	"frappe.get_value",
	"frappe.get_cached_value",
}
#: Query-builder entry points that name a table only when given a literal.
LITERAL_TABLE_READS = {"frappe.qb.from_", "frappe.qb.into", "frappe.qb.update"}

BANNED_GET_ALL = {"frappe.get_all", "frappe.db.get_all"}

STOCK_DOCTYPE = re.compile(r"^Insights .* v3$")
STOCK_SETTINGS = "Insights Settings"

Key = tuple[str, str, str]  # (module, function qualname, doctype or `*` / `raw_sql`)


def read_sites(paths: Iterable[Path]) -> dict[Key, list[int]]:
	"""Every reviewed-kind read site: key -> the lines it appears on."""
	sites: dict[Key, list[int]] = {}
	for path in paths:
		for c in scan.calls(path):
			doctype = None
			if c.name in DOCTYPE_READS:
				doctype = scan.first_string(c.node) or "*"
			elif c.name in LITERAL_TABLE_READS:
				doctype = scan.first_string(c.node)
			elif c.name.split(".")[-1] == "raw_sql":
				doctype = "raw_sql"
			if doctype:
				sites.setdefault((c.module, c.qualname, doctype), []).append(c.lineno)
	return sites


def ledger_rows(text: str) -> tuple[dict[Key, str], list[str]]:
	"""Parse `docs/path2.md` into key -> scoping text, plus any malformed table rows."""
	rows: dict[Key, str] = {}
	malformed: list[str] = []
	for line in text.splitlines():
		if not line.startswith("|") or set(line) <= set("|-: "):
			continue
		cells = [c.strip() for c in line.strip().strip("|").split("|")]
		module = re.fullmatch(r"`([\w.]+)`", cells[0])
		if not module:  # the header row
			continue
		qualname = re.match(r"`([\w.<>]+)`", cells[1]) if len(cells) > 1 else None
		if len(cells) < 5 or not qualname or not cells[2] or not cells[4]:
			malformed.append(line[:100])
			continue
		for doctype in re.split(r"[,;]", cells[2].replace("`", "")):
			rows[(module.group(1), qualname.group(1), doctype.strip())] = cells[4]
	return rows, malformed


def _intelligence_files() -> list[Path]:
	return scan.python_files(*scan.INTELLIGENCE_DIRS)


class ReadSitesAreLedgered(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.sites = read_sites(_intelligence_files())
		cls.ledger, cls.malformed = ledger_rows(LEDGER.read_text(encoding="utf-8"))

	def test_the_ledger_is_well_formed(self):
		self.assertEqual(self.malformed, [], "path2.md rows need module, function, doctype and scoping")
		self.assertTrue(self.ledger)

	def test_every_read_site_has_a_ledger_row(self):
		missing = {
			f"{module}.{func} reads {doctype} (line hint {lines})": "no row in docs/path2.md"
			for (module, func, doctype), lines in sorted(self.sites.items())
			if (module, func, doctype) not in self.ledger
		}
		self.assertEqual(missing, {})

	def test_no_ledger_row_outlives_its_site(self):
		ported = {"nakhoda.intelligence", "nakhoda.api.intelligence"}
		stale = [
			key
			for key in sorted(self.ledger)
			if any(key[0] == p or key[0].startswith(p + ".") for p in ported) and key not in self.sites
		]
		self.assertEqual(stale, [], "ledger rows with no matching read site; delete or fix them")

	def test_the_line_number_is_not_part_of_the_key(self):
		# A site keeps its key when code above it moves.
		src = "import frappe\n\n\ndef f():\n    return frappe.qb.DocType('GL Entry')\n"
		shifted = "import frappe\n# a comment\n# another\n" + src[len("import frappe\n") :]
		keys = []
		for text in (src, shifted):
			found = [
				(c.module, c.qualname, scan.first_string(c.node))
				for c in scan.calls_in(text, Path("x.py"), "x")
				if c.name in DOCTYPE_READS
			]
			keys.append(found)
		self.assertEqual(keys[0], keys[1])
		self.assertEqual(keys[0], [("x", "f", "GL Entry")])


class BannedPatterns(unittest.TestCase):
	def test_frappe_get_all_is_banned(self):
		offences = [
			c.where for path in _intelligence_files() for c in scan.calls(path) if c.name in BANNED_GET_ALL
		]
		self.assertEqual(offences, [], "use frappe.get_list (permission-aware) or a ledgered frappe.qb read")

	def test_stock_insights_doctype_names_stay_in_the_bridge(self):
		offences = []
		for path in _intelligence_files():
			tree = ast.parse(path.read_text(encoding="utf-8"))
			for node in ast.walk(tree):
				if isinstance(node, ast.Constant) and isinstance(node.value, str):
					if STOCK_DOCTYPE.match(node.value) or node.value == STOCK_SETTINGS:
						offences.append(f"{scan.module_name(path)}:{node.lineno}: {node.value!r}")
		self.assertEqual(offences, [], "name stock Insights doctypes only in insights_bridge / the patch")

	def test_the_scan_covers_the_foundation(self):
		names = {scan.module_name(p) for p in _intelligence_files()}
		self.assertIn("nakhoda.intelligence.utils", names)
		self.assertIn("nakhoda.intelligence.permissions", names)


if __name__ == "__main__":
	unittest.main()
