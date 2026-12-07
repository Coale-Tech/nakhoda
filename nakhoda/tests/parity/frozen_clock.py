# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""A frozen clock for parity runs (stdlib only: freezegun is not installed on either bench).

`freeze()` swaps `datetime.datetime` / `datetime.date` for subclasses whose `now`, `utcnow`
and `today` answer the frozen instant, in the `datetime` module and in every module that
already did `from datetime import datetime`, so `frappe.utils.nowdate()`, `date.today()`
and `datetime.now()` all agree. The fork and Nakhoda are measured under this same file.

Limits (shortcut: only Python-level clocks; upgrade to libfaketime if a domain starts
reading the DB clock): `time.time()`, `time.monotonic()`, SQL `NOW()`/`CURDATE()` and
pandas' C-level `Timestamp.now()` keep real time. The fork was grepped for these: none
feeds a payload value (the ibis `today` literal in `lead_conversion` is a Python date).
"""

from __future__ import annotations

import contextlib
import copyreg
import datetime as _dt
import sys

FROZEN_DATE = "2026-09-15"
# 12:00 UTC is 17:30 in Asia/Kolkata and 15:00 in Africa/Nairobi: same calendar day everywhere.
FROZEN_UTC = _dt.datetime(2026, 9, 15, 12, 0, 0, tzinfo=_dt.timezone.utc)

_REAL_DATETIME = _dt.datetime
_REAL_DATE = _dt.date


class _DateMeta(type):
	def __instancecheck__(cls, obj):
		return isinstance(obj, _REAL_DATE)

	def __subclasscheck__(cls, sub):
		return issubclass(sub, _REAL_DATE)


class _DatetimeMeta(type):
	def __instancecheck__(cls, obj):
		return isinstance(obj, _REAL_DATETIME)

	def __subclasscheck__(cls, sub):
		return issubclass(sub, _REAL_DATETIME)


class FakeDate(_REAL_DATE, metaclass=_DateMeta):
	def __new__(cls, *args, **kwargs):
		return _REAL_DATE(*args, **kwargs)

	@classmethod
	def today(cls):
		return FROZEN_UTC.replace(tzinfo=None).date()


class FakeDatetime(_REAL_DATETIME, metaclass=_DatetimeMeta):
	# Constructing always yields a real datetime, so no Fake instance can leak into a payload.
	def __new__(cls, *args, **kwargs):
		return _REAL_DATETIME(*args, **kwargs)

	@classmethod
	def now(cls, tz=None):
		if tz is None:
			return FROZEN_UTC.replace(tzinfo=None)
		return FROZEN_UTC.astimezone(tz)

	@classmethod
	def utcnow(cls):
		return FROZEN_UTC.replace(tzinfo=None)

	@classmethod
	def today(cls):
		return FROZEN_UTC.replace(tzinfo=None)


# Pickle (frappe's Redis cache) saves a class by `module.qualname` and checks it is the same
# object: while frozen, `datetime.datetime` is the fake, so real instances must be reduced to it.
# The bytes written are identical (GLOBAL datetime datetime), so they unpickle on the real class.
for _fake, _name in ((FakeDatetime, "datetime"), (FakeDate, "date")):
	_fake.__module__, _fake.__qualname__ = "datetime", _name


def _reduce_with(fake):
	return lambda obj: (fake, obj.__reduce__()[1])


_REDUCERS = ((_REAL_DATETIME, FakeDatetime), (_REAL_DATE, FakeDate))


def _swap(old, new):
	"""Rebind `old` to `new` in every loaded module's globals (this module excepted)."""
	for module in list(sys.modules.values()):
		if module is sys.modules[__name__]:
			continue
		namespace = getattr(module, "__dict__", None)
		if not isinstance(namespace, dict):
			continue
		for name, value in list(namespace.items()):
			if value is old:
				namespace[name] = new


@contextlib.contextmanager
def freeze():
	"""Freeze the Python clock at `FROZEN_DATE` for the duration of the block.

	Restoring rescans every module, so a module first imported while frozen (the intelligence
	code imports lazily) is put back on the real clock too.
	"""
	for real, fake in _REDUCERS:
		copyreg.pickle(real, _reduce_with(fake))
	_swap(_REAL_DATETIME, FakeDatetime)
	_swap(_REAL_DATE, FakeDate)
	try:
		yield FROZEN_DATE
	finally:
		_swap(FakeDatetime, _REAL_DATETIME)
		_swap(FakeDate, _REAL_DATE)
		for real, _fake in _REDUCERS:
			copyreg.dispatch_table.pop(real, None)
