# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""ES1: the ESG endpoints say the data is not real and carry no figures."""

import unittest
from unittest.mock import patch

from nakhoda.api.intelligence import esg

MESSAGE = "ESG intelligence is not yet backed by real data"


def _numbers(value):
	if isinstance(value, bool):
		return []
	if isinstance(value, (int, float)):
		return [value]
	if isinstance(value, dict):
		return [n for v in value.values() for n in _numbers(v)]
	if isinstance(value, (list, tuple)):
		return [n for v in value for n in _numbers(v)]
	return []


class EsgNotImplemented(unittest.TestCase):
	def _call(self, fn, *a):
		with patch.object(esg.frappe, "has_permission", return_value=True) as perm:
			out = fn(*a)
		perm.assert_called_once()
		return out

	def test_overview_states_it_is_not_backed_by_real_data(self):
		out = self._call(esg.get_esg_overview, "YTD")
		self.assertEqual(out["status"], "success")
		self.assertEqual(out["data"], {"status": "not_implemented", "message": MESSAGE})

	def test_export_does_the_same(self):
		out = self._call(esg.export_esg_report, "pdf")
		self.assertEqual(out["data"], {"status": "not_implemented", "message": MESSAGE})

	def test_no_figure_of_any_kind_is_returned(self):
		for fn, arg in ((esg.get_esg_overview, "YTD"), (esg.export_esg_report, "xlsx")):
			self.assertEqual(_numbers(self._call(fn, arg)), [], fn.__name__)

	def test_every_period_gets_the_same_answer(self):
		answers = {str(self._call(esg.get_esg_overview, p)["data"]) for p in ("MTD", "QTD", "YTD", "TTM")}
		self.assertEqual(len(answers), 1)

	def test_permission_is_still_checked_first(self):
		with patch.object(esg.frappe, "has_permission", side_effect=PermissionError):
			with self.assertRaises(PermissionError):
				esg.get_esg_overview("YTD")
