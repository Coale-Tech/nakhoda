# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Capture the fork's reference outputs for `test_intelligence_parity`. Runs INSIDE the fork bench.

	cd ~/ERPNext/nakhoda_scratch_fork/sites
	../env/bin/python <repo>/nakhoda/tests/parity/capture_fork.py --site nkjf.localhost

It never edits the fork. Per run: clear the fork's own cache (`frappe.clear_cache()` and
`redis-cli -p <redis_cache port> flushall`, port asserted to be 13076), freeze the Python clock at 2026-09-15, call every
`registry.ENTRIES` endpoint as Administrator twice (the cache is flushed and the connection
re-opened between the passes), pass each result through the fork's own `sanitize_for_json`, and
write one file per domain plus `_degenerate.json` and `entities.json` into the reference
directory (default `/Users/mac/ERPNext/nakhoda_parity_reference`, outside every git repository
because the files hold real figures and party names).

The second pass finds what the fork itself does not reproduce: leaves that change between two
identical runs (`volatile`: timings, ids) and lists whose order is unspecified (`unordered`).
Endpoints that raise, or return an error / insufficient_data / empty payload, are written to
`_degenerate.json`: the parity test counts them UNVERIFIED, never passing.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import frozen_clock
import parity_core as core
import registry


class _AIOff:
	"""Stands in for the AI client so `get_dashboard` never leaves the machine."""

	def is_enabled(self):
		return False


def log(msg):
	print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def flush_fork_cache(sites_path):
	"""redis-cli flushall on the fork's own cache port; `connect` then runs frappe.clear_cache()."""
	conf = json.loads((Path(sites_path) / "common_site_config.json").read_text())
	port = conf["redis_cache"].rsplit(":", 1)[1].rstrip("/")
	assert port == "13076", f"refusing to flush redis on port {port}: not the fork bench's cache"
	subprocess.run(["redis-cli", "-p", port, "flushall"], check=True, capture_output=True)


def connect(frappe, site, sites_path):
	frappe.init(site=site, sites_path=sites_path)
	frappe.connect()
	frappe.clear_cache()
	frappe.set_user("Administrator")


def entities(frappe):
	"""The fixed arguments' real names, picked deterministically from the data."""
	get = frappe.get_all

	def top(doctype, field, measure, filters, n=1):
		rows = get(
			doctype,
			filters=filters,
			fields=[field, {measure[0]: measure[1], "as": "m"}],
			group_by=field,
			order_by=f"m desc, {field} asc",
			limit_page_length=n,
		)
		return [r[field] for r in rows]

	def fiscal_year(day):
		rows = get(
			"Fiscal Year",
			filters={"year_start_date": ("<=", day), "year_end_date": (">=", day)},
			fields=["name"],
			order_by="year_start_date desc",
			limit_page_length=1,
		)
		return rows[0].name if rows else None

	companies = get("Company", fields=["name"], order_by="creation asc")
	items = top("Sales Invoice Item", "item_code", ("SUM", "base_net_amount"), {"docstatus": 1}, 2)
	return {
		"company": companies[0].name,
		"company_count": len(companies),
		"customer": top("Sales Invoice", "customer", ("SUM", "base_net_total"), {"docstatus": 1})[0],
		"item": items[0],
		"cart_items": items,
		"supplier": top("Purchase Order", "supplier", ("COUNT", "name"), {"docstatus": 1})[0],
		"purchase_item": top("Purchase Order Item", "item_code", ("COUNT", "name"), {"docstatus": 1})[0],
		"invoice_period": "2026-03",
		"fy_full": fiscal_year("2025-09-30"),
		"fy_narrow": fiscal_year(frozen_clock.FROZEN_DATE),
	}


class Timeout(Exception):
	pass


def _alarm(signum, frame):
	raise Timeout("endpoint timed out")


def call(frappe, entry, ents, timeout, sanitize):
	kwargs = registry.resolve(entry, ents)
	started = time.monotonic()
	signal.signal(signal.SIGALRM, _alarm)
	signal.alarm(timeout)
	try:
		with contextlib.ExitStack() as stack:
			if entry.get("ai_off"):
				stack.enter_context(_patched_ai())
			func = frappe.get_attr(entry["fork"])
			result = func(**kwargs)
			native = core.to_native(sanitize(result))
		out = {"status": "ok", "native": native}
	except BaseException as exc:
		if isinstance(exc, KeyboardInterrupt):
			raise
		out = {
			"status": "error",
			"error": {"type": type(exc).__name__, "message": str(exc)[:400]},
			"traceback": traceback.format_exc()[-1500:],
		}
	finally:
		signal.alarm(0)
		frappe.db.rollback()  # the search endpoints log a row; nothing here is meant to persist
	out["seconds"] = round(time.monotonic() - started, 2)
	out["kwargs"] = kwargs
	return out


@contextlib.contextmanager
def _patched_ai():
	from insights.ai.provider_factory import AIProviderFactory

	original = AIProviderFactory.__dict__["get_client"]
	AIProviderFactory.get_client = staticmethod(lambda *a, **k: _AIOff())
	try:
		yield
	finally:
		AIProviderFactory.get_client = original


def versions():
	out = {"python": sys.version.split()[0]}
	for name in (
		"pandas",
		"numpy",
		"ibis",
		"duckdb",
		"sqlglot",
		"scipy",
		"sklearn",
		"statsmodels",
		"pyarrow",
	):
		try:
			module = __import__(name)
			out[name] = module.__version__
		except Exception:
			out[name] = None
	return out


def run_pass(frappe, entries, ents, args, sanitize, label):
	log(f"pass {label}: {len(entries)} endpoints")
	results = {}
	for i, entry in enumerate(entries, 1):
		out = call(frappe, entry, ents, args.timeout, sanitize)
		results[entry["id"]] = out
		flag = out["status"] if out["status"] == "ok" else f"ERROR {out['error']['type']}"
		log(f"  {label} {i}/{len(entries)} {entry['id']} {out['seconds']}s {flag}")
	return results


def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("--site", default="nkjf.localhost")
	parser.add_argument(
		"--sites-path", default=str(Path("~/ERPNext/nakhoda_scratch_fork/sites").expanduser())
	)
	parser.add_argument("--out", default=core.ref_dir())
	parser.add_argument("--only", help="substring of an entry id (partial capture: writes nothing global)")
	parser.add_argument("--passes", type=int, default=2, choices=(1, 2))
	parser.add_argument("--timeout", type=int, default=1500)
	args = parser.parse_args()

	sites_path = Path(args.sites_path).resolve()
	os.chdir(sites_path)
	out_dir = Path(args.out)
	out_dir.mkdir(parents=True, exist_ok=True)
	captured_at = time.strftime("%Y-%m-%d %H:%M:%S")  # real clock, read before the freeze

	flush_fork_cache(sites_path)
	import frappe

	registry.build()
	only = args.only.split(",") if args.only else []
	entries = [e for e in registry.ENTRIES if not only or any(s in e["id"] for s in only)]
	started = time.monotonic()

	connect(frappe, args.site, ".")
	from insights.api import serialization
	from insights.api.ml import utils as ml_utils

	sanitize_for_json = serialization.sanitize_for_json
	# The executive rollup forks one child per pipeline; after a long run a child deadlocks on a
	# lock inherited from the parent. Serial gives the same payload (and is what in_test does).
	ml_utils.fork_map = lambda thunks: [fn() for fn in thunks]

	ents = entities(frappe)
	log(f"entities: {ents['company_count']} company, FY {ents['fy_full']}/{ents['fy_narrow']}")
	(out_dir / "entities.json").write_text(json.dumps(ents, indent=1))

	core.preload(frappe.get_attr, [e["fork"] for e in entries])  # on the real clock, see parity_core.PRELOAD

	with frozen_clock.freeze():
		first = run_pass(frappe, entries, ents, args, sanitize_for_json, "p1")
		second = {}
		if args.passes == 2:
			frappe.clear_cache()
			frappe.destroy()
			flush_fork_cache(sites_path)
			connect(frappe, args.site, ".")
			second = run_pass(frappe, entries, ents, args, sanitize_for_json, "p2")
		frappe.destroy()

	log("passes finished; diffing and writing")
	domains: dict[str, dict] = {}
	degenerate: dict[str, str] = {}
	for entry in entries:
		a, b = first[entry["id"]], second.get(entry["id"])
		record = {
			"id": entry["id"],
			"fork": entry["fork"],
			"nakhoda": entry["nakhoda"],
			"window": entry["window"],
			"relaxed": entry["relaxed"],
			"kwargs": a["kwargs"],
			"status": a["status"],
			"seconds": a["seconds"],
			"volatile": [],
			"unordered": [],
			"noise": 0.0,
		}
		if a["status"] == "error":
			record["error"] = a["error"]
			record["traceback"] = a["traceback"]
			if b is not None and (b["status"] != "error" or b["error"]["type"] != a["error"]["type"]):
				record["flaky"] = True
			degenerate[entry["id"]] = f"error:{a['error']['type']}"
		else:
			native = a["native"]
			if b is not None:
				if b["status"] == "error":
					record["flaky"] = True
				else:
					found = core.discover(native, b["native"])
					record["volatile"], record["unordered"], record["noise"] = (
						found["volatile"],
						found["unordered"],
						found["noise"],
					)
			reason = core.classify(native)
			if reason:
				degenerate[entry["id"]] = reason
			record["stats"] = core.leaf_stats(native)
			core.apply_masks(native, record["volatile"], record["unordered"])
			record["result"] = core.shrink(native)
		domains.setdefault(entry["domain"], {})[entry["id"]] = record

	if args.only:
		out_dir = out_dir / f"partial-{int(time.time())}"
		out_dir.mkdir()
	meta = {
		"captured_at": captured_at,
		"frozen_date": frozen_clock.FROZEN_DATE,
		"site": args.site,
		"versions": versions(),
		"passes": args.passes,
		"company_count": ents["company_count"],
		"runtime_seconds": round(time.monotonic() - started, 1),
	}
	for domain, recs in domains.items():
		(out_dir / f"{domain}.json").write_text(json.dumps({"meta": meta, "entries": recs}, default=str))
	counts = {}
	for domain, recs in domains.items():
		counts[domain] = {
			"entries": len(recs),
			"degenerate": sum(1 for i in recs if i in degenerate),
			"errors": sum(1 for r in recs.values() if r["status"] == "error"),
		}
	(out_dir / "_degenerate.json").write_text(
		json.dumps({"meta": meta, "counts_by_domain": counts, "entries": degenerate}, indent=1)
	)
	log(f"done: {len(entries)} entries, {len(degenerate)} degenerate, {round(time.monotonic() - started)}s")


if __name__ == "__main__":
	main()
