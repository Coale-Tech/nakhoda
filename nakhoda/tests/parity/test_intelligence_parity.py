# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`test_intelligence_parity`: every ported endpoint returns what the fork returned.

Site test (needs the Nakhoda scratch site loaded with the jkm data the fork reference was
captured from). The references are written by `capture_fork.py` into a directory OUTSIDE the
repository, `$NAKHODA_PARITY_REF` (default `/Users/mac/ERPNext/nakhoda_parity_reference`), because
they hold real figures and party names. When that directory is missing the test skips.

	bench --site nkjn.localhost run-tests --app nakhoda --module nakhoda.tests.parity.test_intelligence_parity
	bench --site nkjn.localhost run-tests --app nakhoda --module nakhoda.tests.parity.test_intelligence_parity --test test_parity_customer

Each registry entry is called as Administrator under the same frozen clock (2026-09-15) as the
capture, with the Nakhoda caches cleared first. Both sides are normalised by `parity_core`
(ints/floats/Decimals/numpy scalars compare as numbers; datetime at midnight == date; cache flags
dropped) and compared at rtol=atol=1e-9, except the `registry.RELAXED` ML paths (1e-6, see the
comment there). Fork-vs-fork noise found by the capture's second pass (`volatile` leaves,
`unordered` lists) is masked on both sides; that is the only order-insensitivity.

The summary printed at the end, per domain:
- verified              the payload carries data and equals the reference;
- degenerate-unverified the reference is empty / insufficient_data / not_implemented / an error
                        (`_degenerate.json`): compared anyway, but never counted as passing;
- skipped               no reference for the entry (partial capture);
- FAILED                a difference (listed).
"""

from __future__ import annotations

import contextlib
import json
import os
import unittest
from collections import Counter, defaultdict
from pathlib import Path

import frappe

from nakhoda.tests.parity import frozen_clock, registry
from nakhoda.tests.parity import parity_core as core

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase

AI_FACTORY = "nakhoda.intelligence.ai.provider_factory.AIProviderFactory"
CACHE_PATTERNS = ("insights_ml*", "nakhoda*", "insights*")


class _AIOff:
	def is_enabled(self):
		return False


@contextlib.contextmanager
def _ai_off():
	factory = frappe.get_attr(AI_FACTORY)
	original = factory.__dict__["get_client"]
	factory.get_client = staticmethod(lambda *a, **k: _AIOff())
	try:
		yield
	finally:
		factory.get_client = original


def _load_reference():
	root = Path(core.ref_dir())
	if not (root / "entities.json").exists() or not (root / "_degenerate.json").exists():
		return None
	degenerate = json.loads((root / "_degenerate.json").read_text())["entries"]
	entities = json.loads((root / "entities.json").read_text())
	domains = {}
	for path in root.glob("*.json"):
		if path.name in ("entities.json", "_degenerate.json"):
			continue
		domains[path.stem] = json.loads(path.read_text())
	return {"entities": entities, "degenerate": degenerate, "domains": domains}


@contextlib.contextmanager
def _db_clock(day: str):
	"""Pin the MariaDB session clock (NOW/CURDATE) to the day the fork reference was captured.

	`frozen_clock` freezes only Python; SQL CURDATE() (analytics receivable ageing, risk supplier
	delay) kept real time, so those payloads moved with the calendar. The capture ran with the
	real DB clock, so the reference carries its `captured_at` day: reproduce it here.
	"""
	frappe.db.sql("SET SESSION timestamp = UNIX_TIMESTAMP(%s)", (f"{day} 12:00:00",))
	try:
		yield
	finally:
		frappe.db.sql("SET SESSION timestamp = DEFAULT")


def _clear_caches():
	frappe.clear_cache()
	for pattern in CACHE_PATTERNS:
		frappe.cache.delete_keys(pattern)


class TestIntelligenceParity(SiteTestCase):
	REFERENCE = None
	STATS: dict[str, Counter] = defaultdict(Counter)
	FAILED: list[str] = []

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.REFERENCE = _load_reference()
		# The reference holds the jkm data's numbers; on any other site every entry would fail.
		if cls.REFERENCE and not frappe.db.exists("Customer", cls.REFERENCE["entities"]["customer"]):
			cls.REFERENCE = None
		registry.build()
		# Same as the capture: serial, whatever the in_test flag says.
		utils = frappe.get_module("nakhoda.intelligence.utils")
		cls._fork_map, utils.fork_map = utils.fork_map, lambda thunks: [fn() for fn in thunks]

	@classmethod
	def tearDownClass(cls):
		frappe.get_module("nakhoda.intelligence.utils").fork_map = cls._fork_map
		cls._print_summary()
		super().tearDownClass()

	@classmethod
	def _print_summary(cls):
		if not cls.STATS:
			return
		lines = ["", "intelligence parity (verified / degenerate-unverified / skipped / FAILED)"]
		total = Counter()
		for domain in sorted(cls.STATS):
			c = cls.STATS[domain]
			total.update(c)
			lines.append(
				f"  {domain:<18} {c['verified']:>4} / {c['degenerate']:>4} / {c['skipped']:>4} / {c['failed']:>4}"
			)
		lines.append(
			f"  {'TOTAL':<18} {total['verified']:>4} / {total['degenerate']:>4} / {total['skipped']:>4} / {total['failed']:>4}"
		)
		lines.extend(f"  FAILED {item}" for item in cls.FAILED[:60])
		print("\n".join(lines))
		# The runner swallows stdout from tearDownClass; keep the table where a script can read it.
		if path := os.environ.get("NAKHODA_PARITY_SUMMARY"):
			with open(path, "a") as fh:
				fh.write("\n".join(lines) + "\n")

	def _check_domain(self, domain):
		if self.REFERENCE is None:
			self.skipTest(
				f"no parity reference at {core.ref_dir()}, or this site lacks its jkm data (run capture_fork.py in the fork bench)"
			)
		reference = self.REFERENCE["domains"].get(domain, {}).get("entries", {})
		entities = self.REFERENCE["entities"]
		degenerate = self.REFERENCE["degenerate"]
		entries = [e for e in registry.ENTRIES if e["domain"] == domain]
		stats = self.STATS[domain]

		frappe.set_user("Administrator")
		core.preload(frappe.get_attr, [e["nakhoda"] for e in entries])  # real clock, as in the capture
		_clear_caches()
		captured = self.REFERENCE["domains"][domain]["meta"]["captured_at"][:10]
		with _db_clock(captured), frozen_clock.freeze():
			for entry in entries:
				ref = reference.get(entry["id"])
				if ref is None:
					stats["skipped"] += 1
					continue
				with self.subTest(entry["id"]):
					problems = self._run_entry(entry, ref, entities)
					if problems:
						stats["failed"] += 1
						self.FAILED.append(f"{entry['id']}: {problems[0]}")
						self.fail(f"{entry['id']}\n  " + "\n  ".join(problems))
					elif (
						entry["id"] in degenerate
						or entry["id"].split("[")[0] in registry.FORK_NONDETERMINISTIC
					):
						stats["degenerate"] += 1  # unverified: the fork's sample is arbitrary
					else:
						stats["verified"] += 1

	@staticmethod
	def _call(entry, entities):
		"""The endpoint's native payload, or the exception it raised."""
		kwargs = registry.resolve(entry, entities)
		try:
			with contextlib.ExitStack() as stack:
				if entry.get("ai_off"):
					stack.enter_context(_ai_off())
				result = frappe.get_attr(entry["nakhoda"])(**kwargs)
				from nakhoda.intelligence.serialization import sanitize_for_json

				return core.to_native(sanitize_for_json(result))
		except Exception as exc:
			return exc
		finally:
			frappe.db.rollback()  # search endpoints log a row; nothing here is meant to persist

	def _run_entry(self, entry, ref, entities):
		got = self._call(entry, entities)
		if isinstance(got, Exception):
			exc = got
			if ref["status"] == "error":
				# Compared by type only: the message text may legitimately name the new module path.
				if type(exc).__name__ == ref["error"]["type"]:
					return []
				return [f"raised {type(exc).__name__}: {str(exc)[:200]} (fork raised {ref['error']['type']})"]
			return [f"raised {type(exc).__name__}: {str(exc)[:300]} (fork returned data)"]
		if ref["status"] == "error":
			return [f"returned data (fork raised {ref['error']['type']}: {ref['error']['message'][:120]})"]
		base = entry["id"].split("[")[0]
		extra = registry.EXTRA_UNORDERED.get(base, [])
		core.apply_masks(got, ref["volatile"], [*ref["unordered"], *extra])
		core.apply_masks(ref["result"], [], extra)
		excluded = registry.FORK_NONDETERMINISTIC.get(base, [])
		core.blank(got, excluded)
		core.blank(ref["result"], excluded)
		got = core.shrink(got)
		relaxed = ref["relaxed"]
		return core.compare(
			ref["result"],
			got,
			rtol=core.RELAXED_RTOL if relaxed else core.RTOL,
			atol=core.RELAXED_ATOL if relaxed else core.ATOL,
			check_hash=not relaxed,
		)


def _domain_test(domain):
	def test(self):
		self._check_domain(domain)

	test.__name__ = f"test_parity_{domain}"
	return test


registry.build()
for _domain in sorted({e["domain"] for e in registry.ENTRIES}):
	setattr(TestIntelligenceParity, f"test_parity_{_domain}", _domain_test(_domain))


if __name__ == "__main__":
	unittest.main()
