# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""`warm_all` falls back to `_DASHBOARD_ENDPOINTS` when nobody has opened a dashboard; a path that
does not resolve warms nothing and fails only inside a background job."""

import importlib
import unittest

from nakhoda.intelligence.utils import _DASHBOARD_ENDPOINTS


class WarmEndpoints(unittest.TestCase):
	def test_every_fallback_endpoint_is_a_whitelisted_function(self):
		bad = []
		for path in _DASHBOARD_ENDPOINTS:
			module, name = path.rsplit(".", 1)
			fn = getattr(importlib.import_module(module), name, None)
			if not callable(fn) or fn not in __import__("frappe").whitelisted:
				bad.append(path)
		self.assertEqual(bad, [])
