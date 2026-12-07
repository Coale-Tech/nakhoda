# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Normalisation and comparison shared by `capture_fork.py` and `test_intelligence_parity.py`.

Stdlib only (numpy/pandas values are handled by duck typing), so it loads in either bench.
Both sides go through the same functions, so a difference can only come from the endpoints.

Pipeline for one endpoint result:
	to_native -> drop cache flags -> (apply volatile/unordered masks) -> shrink -> compare

- to_native: JSON-native tree. ints/floats/Decimals/numpy scalars become int or float (equal
  numbers compare equal whatever their type, which absorbs the PyArrow vs cursor dtype
  difference of `ibis_source`); a datetime at midnight and a date both become `YYYY-MM-DD`;
  NaN/inf/NaT become None.
- shrink: a list longer than ROW_LIMIT keeps its first ROW_LIMIT items plus its length and a
  SHA-256 of the whole list (floats rounded to 9 significant digits for the hash).
- volatile/unordered: discovered by the capture running the fork twice. A leaf that differs
  between two identical runs is `volatile` (timings, uuids); a list whose items are the same
  multiset in a different order is `unordered` (the fork leaves that order unspecified).
"""

from __future__ import annotations

import datetime as _dt
import decimal
import hashlib
import json
import math
import os

REF_DIR_DEFAULT = "/Users/mac/ERPNext/nakhoda_parity_reference"
ROW_LIMIT = 200
VOLATILE = "__volatile__"
# Cache bookkeeping, not payload: the two sides do not share a cache.
CACHE_FLAGS = frozenset({"cached", "from_cache", "cache_hit", "refreshing"})
RTOL = ATOL = 1e-9
RELAXED_RTOL = RELAXED_ATOL = 1e-6


def ref_dir():
	return os.environ.get("NAKHODA_PARITY_REF") or REF_DIR_DEFAULT


# ---------------------------------------------------------------- to_native


def to_native(obj):
	if obj is None or isinstance(obj, (bool, str)):
		return obj
	if isinstance(obj, dict):
		return {str(k): to_native(v) for k, v in obj.items() if str(k) not in CACHE_FLAGS}
	if isinstance(obj, (list, tuple)):
		return [to_native(v) for v in obj]
	if isinstance(obj, (set, frozenset)):
		return sorted((to_native(v) for v in obj), key=lambda v: json.dumps(v, sort_keys=True, default=str))
	if isinstance(obj, int):
		return int(obj)
	if isinstance(obj, float):
		return obj if math.isfinite(obj) else None
	if isinstance(obj, decimal.Decimal):
		return to_native(float(obj))
	if isinstance(obj, _dt.datetime):
		if obj.tzinfo is not None:
			obj = obj.astimezone(_dt.timezone.utc).replace(tzinfo=None)
		if obj.time() == _dt.time(0):
			return obj.date().isoformat()
		return obj.isoformat()
	if isinstance(obj, _dt.date):
		return obj.isoformat()
	if isinstance(obj, _dt.time):
		return obj.isoformat()
	if isinstance(obj, _dt.timedelta):
		return obj.total_seconds()
	name = type(obj).__name__
	if name in ("NaTType", "NAType"):
		return None
	if hasattr(obj, "dtype") and hasattr(obj, "item") and getattr(obj, "shape", None) == ():
		return to_native(obj.item())
	if hasattr(obj, "tolist"):
		return to_native(obj.tolist())
	if isinstance(obj, bytes):
		return obj.decode("utf-8", "replace")
	return str(obj)


# ---------------------------------------------------------------- canonical / shrink


def _canon(obj):
	"""A tolerance-stable form for hashing and for ordering unordered lists."""
	if isinstance(obj, bool) or obj is None or isinstance(obj, str):
		return obj
	if isinstance(obj, (int, float)):
		value = float(f"{float(obj):.9g}")
		return int(value) if value.is_integer() and abs(value) < 1e15 else value
	if isinstance(obj, list):
		return [_canon(v) for v in obj]
	if isinstance(obj, dict):
		return {k: _canon(v) for k, v in sorted(obj.items())}
	return obj


def canon_json(obj):
	return json.dumps(_canon(obj), sort_keys=True, separators=(",", ":"))


def shrink(obj):
	if isinstance(obj, dict):
		return {k: shrink(v) for k, v in obj.items()}
	if isinstance(obj, list):
		if len(obj) > ROW_LIMIT:
			return {
				"__rows__": len(obj),
				"__sha256__": hashlib.sha256(canon_json(obj).encode()).hexdigest(),
				"head": [shrink(v) for v in obj[:ROW_LIMIT]],
			}
		return [shrink(v) for v in obj]
	return obj


# ---------------------------------------------------------------- paths


def get_path(obj, path):
	for key in path:
		obj = obj[key]
	return obj


def set_path(obj, path, value):
	"""Set `path` if it exists; False when the structure does not have it."""
	try:
		parent = get_path(obj, path[:-1])
		parent[path[-1]]
		parent[path[-1]] = value
		return True
	except (KeyError, IndexError, TypeError):
		return False


def _nodes_at(obj, path):
	"""Nodes found at `path`; a `*` element fans out over every item of a list."""
	nodes = [obj]
	for key in path:
		nxt = []
		for node in nodes:
			try:
				if key == "*":
					nxt.extend(node)
				else:
					nxt.append(node[key])
			except (KeyError, IndexError, TypeError):
				continue
		nodes = nxt
	return nodes


def _lists_at(obj, path):
	"""Lists found at `path`."""
	return [n for n in _nodes_at(obj, path) if isinstance(n, list)]


def blank(native, paths):
	"""Replace the value at each path (`*` allowed) with VOLATILE, in place."""
	for path in paths:
		for parent in _nodes_at(native, path[:-1]):
			try:
				parent[path[-1]]
				parent[path[-1]] = VOLATILE
			except (KeyError, IndexError, TypeError):
				continue
	return native


def apply_masks(native, volatile, unordered):
	"""Blank volatile leaves and sort unordered lists, in place; returns `native`."""
	for path in unordered:
		for items in _lists_at(native, path):
			items.sort(key=canon_json)
	for path in volatile:
		set_path(native, path, VOLATILE)
	return native


# ---------------------------------------------------------------- discovery (fork vs fork)


def _num(x):
	return isinstance(x, (int, float)) and not isinstance(x, bool)


def discover(a, b, path=(), out=None):
	"""Diff two captures of the same endpoint. Fills out = {"volatile": [], "unordered": [], "noise": float}."""
	if out is None:
		out = {"volatile": [], "unordered": [], "noise": 0.0}
	if isinstance(a, dict) and isinstance(b, dict):
		for key in sorted(set(a) | set(b)):
			if key not in a or key not in b:
				out["volatile"].append([*path, key])
			else:
				discover(a[key], b[key], (*path, key), out)
	elif isinstance(a, list) and isinstance(b, list):
		if len(a) != len(b):
			out["volatile"].append(list(path))
			return out
		ca, cb = [canon_json(x) for x in a], [canon_json(x) for x in b]
		if ca != cb and sorted(ca) == sorted(cb):
			out["unordered"].append(list(path))
		else:
			for i, (x, y) in enumerate(zip(a, b)):
				discover(x, y, (*path, i), out)
	elif _num(a) and _num(b):
		if a != b:
			rel = abs(a - b) / max(abs(a), abs(b), 1e-300)
			if rel <= RTOL:
				out["noise"] = max(out["noise"], rel)
			else:
				out["volatile"].append(list(path))
	elif a != b:
		out["volatile"].append(list(path))
	return out


# ---------------------------------------------------------------- compare (reference vs Nakhoda)


# Deliberate renames (user-approved): the fork's names map to Nakhoda's. Reference side only.
_RENAMES = (
	("insights.ml.scheduler.", "nakhoda.intelligence.scheduler."),
	("Insights Settings", "Nakhoda Intelligence Settings"),
)


def _rename(text: str) -> str:
	for old, new in _RENAMES:
		text = text.replace(old, new)
	return text


def compare(ref, got, rtol=RTOL, atol=ATOL, limit=15, check_hash=True):
	"""Return a list of human-readable mismatches (empty means equal)."""
	problems: list[str] = []

	def walk(a, b, path):
		if len(problems) >= limit:
			return
		where = "$" + "".join(f"[{p!r}]" for p in path)
		if a == VOLATILE or b == VOLATILE:
			return
		if isinstance(a, dict) and isinstance(b, dict):
			if "__rows__" in a or "__rows__" in b:
				if a.get("__rows__") != b.get("__rows__"):
					problems.append(f"{where}: row count {a.get('__rows__')} != {b.get('__rows__')}")
					return
				if check_hash and a.get("__sha256__") != b.get("__sha256__"):
					problems.append(f"{where}: rows differ beyond the first {ROW_LIMIT} (hash)")
				walk(a.get("head"), b.get("head"), (*path, "head"))
				return
			for key in sorted(set(a) | set(b)):
				if key not in a:
					problems.append(f"{where}: key {key!r} only in Nakhoda")
				elif key not in b:
					problems.append(f"{where}: key {key!r} only in fork")
				else:
					walk(a[key], b[key], (*path, key))
		elif isinstance(a, list) and isinstance(b, list):
			if len(a) != len(b):
				problems.append(f"{where}: length {len(a)} != {len(b)}")
				return
			for i, (x, y) in enumerate(zip(a, b)):
				walk(x, y, (*path, i))
		elif _num(a) and _num(b):
			if not math.isclose(a, b, rel_tol=rtol, abs_tol=atol):
				problems.append(f"{where}: {a!r} != {b!r}")
		elif isinstance(a, str) and isinstance(b, str) and _rename(a) == b:
			return
		elif a != b:
			problems.append(f"{where}: {a!r} != {b!r}")

	walk(ref, got, ())
	return problems


# ---------------------------------------------------------------- degenerate classification

_ENVELOPE = {"status", "message", "success", "error", "detail"}
_BAD_STATUS = {
	"error",
	"warming",
	"insufficient_data",
	"not_implemented",
	"no_data",
	"unavailable",
	"disabled",
}


def _leaves(obj, top=True):
	"""Yield (is_nonempty) for every leaf outside the envelope keys at the top level."""
	if isinstance(obj, dict):
		for k, v in obj.items():
			if top and k in _ENVELOPE:
				continue
			yield from _leaves(v, False)
	elif isinstance(obj, list):
		for v in obj:
			yield from _leaves(v, False)
	elif obj is None or obj == "" or obj == VOLATILE:
		yield False
	elif _num(obj):
		yield obj != 0
	elif isinstance(obj, bool):
		yield bool(obj)
	else:
		yield True


def _statuses(obj, depth=0):
	if depth > 3 or not isinstance(obj, dict):
		return
	status = obj.get("status")
	if isinstance(status, str):
		yield status
	if obj.get("configured") is False:
		yield "unconfigured"
	for v in obj.values():
		yield from _statuses(v, depth + 1)


def classify(native):
	"""None when the payload carries data, else a short reason (the endpoint is then UNVERIFIED)."""
	bad = sorted({s for s in _statuses(native) if s in _BAD_STATUS or s == "unconfigured"})
	if bad:
		return "status:" + ",".join(bad)
	if not any(_leaves(native)):
		return "empty"
	return None


def leaf_stats(native):
	flags = list(_leaves(native))
	return {"leaves": len(flags), "nonzero": sum(flags)}


# Imported before the clock freezes. A library first imported while `datetime.date` is the fake
# registers the fake in its type-dispatch tables (ibis then rejects real dates), and the freeze
# only rebinds module globals, so that damage would outlive it. Import errors are ignored:
# a bench that lacks a library cannot have the problem.
PRELOAD = (
	"numpy",
	"pandas",
	"pyarrow",
	"pyarrow.compute",
	"duckdb",
	"sqlglot",
	"ibis",
	"ibis.backends.mysql",
	"ibis.backends.duckdb",
	"ibis.expr.datatypes",
	"scipy.stats",
	"scipy.optimize",
	"scipy.signal",
	"sklearn.cluster",
	"sklearn.ensemble",
	"sklearn.linear_model",
	"sklearn.metrics",
	"sklearn.model_selection",
	"sklearn.preprocessing",
	"sklearn.decomposition",
	"sklearn.neighbors",
	"sklearn.isotonic",
	"statsmodels.api",
	"statsmodels.tsa.api",
	"statsmodels.tsa.holtwinters",
	"statsmodels.tsa.arima.model",
)


def preload(get_attr, dotted_paths):
	"""Import the heavy libraries and every endpoint's module on the real clock."""
	import importlib

	for name in PRELOAD:
		try:
			importlib.import_module(name)
		except ImportError:
			pass
	for path in sorted(set(dotted_paths)):
		get_attr(path)
