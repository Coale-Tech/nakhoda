import unittest

from nakhoda.intelligence.utils import _stamp


class TestGeneratedAtStamp(unittest.TestCase):
	def test_enveloped_success_gets_a_server_time_and_keeps_its_own(self):
		self.assertIn("generated_at", _stamp({"status": "success", "data": {"x": 1}})["data"])
		kept = _stamp({"status": "success", "data": {"generated_at": "2020-01-01T00:00:00"}})
		self.assertEqual(kept["data"]["generated_at"], "2020-01-01T00:00:00")

	def test_flat_success_is_stamped_and_an_error_is_not(self):
		self.assertIn("generated_at", _stamp({"status": "success", "kpis": {}}))
		self.assertNotIn("generated_at", _stamp({"status": "error", "message": "x"}))
