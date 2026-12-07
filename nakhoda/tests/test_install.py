import unittest
from unittest import mock

from nakhoda import install


class InsightsRange(unittest.TestCase):
	def _raises(self, version):
		# frappe.throw needs a site; the contract here is "raise, never return False".
		with mock.patch.object(install.frappe, "throw", side_effect=RuntimeError) as throw:
			try:
				install.check_insights_version(version)
			except RuntimeError:
				return True
			assert not throw.called
			return False

	def test_inside_range_passes(self):
		for v in ("3.50.0", "3.51.0", "3.99.1", "3.60.0-dev"):
			self.assertFalse(self._raises(v), v)

	def test_outside_range_raises(self):
		for v in ("3.49.9", "3.2.0-dev", "4.0.0", "4.0.0-dev"):
			self.assertTrue(self._raises(v), v)


class FrappeFloor(unittest.TestCase):
	def _raises(self, version):
		with mock.patch.object(install.frappe, "throw", side_effect=RuntimeError):
			try:
				install.check_frappe_version(version)
			except RuntimeError:
				return True
			return False

	def test_flow_floor(self):
		for v in ("16.60.0", "16.61.0", "17.0.0-dev"):
			self.assertFalse(self._raises(v), v)
		for v in ("15.123.1", "16.35.0", "16.59.9"):
			self.assertTrue(self._raises(v), v)
