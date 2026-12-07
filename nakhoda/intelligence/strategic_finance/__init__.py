# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Strategic Finance Intelligence.

This package is the clearest case for lazy re-exports, because it has no
circular import at all: `model.py` imports its siblings by full path and the
leaf modules import nothing from `insights`. It still deadlocked.

An eager `__init__` is sufficient on its own. Holding the package lock while
importing a subtree is the hazard; a second thread importing any submodule
directly is all it takes to close the loop:

    _DeadlockError: deadlock detected by
        _ModuleLock('nakhoda.intelligence.strategic_finance.data')

which is verbatim what production reported. Reproduced by `repro_deadlock.py`.
"""

from typing import Any

_LAZY_MAP = {
    "StrategicFinanceIntelligence": "nakhoda.intelligence.strategic_finance.model",
    "run_strategic_finance_intelligence": "nakhoda.intelligence.strategic_finance.model",
    "run_strategic_finance_period": "nakhoda.intelligence.strategic_finance.model",
    "sanitize_for_json": "nakhoda.intelligence.strategic_finance.data",
}

__all__ = list(_LAZY_MAP)

def __getattr__(name: str) -> Any:
    if name in _LAZY_MAP:
        import importlib

        return getattr(importlib.import_module(_LAZY_MAP[name]), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
