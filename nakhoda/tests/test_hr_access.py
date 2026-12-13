"""H6: payroll and headcount aggregates need an HR role; plain Employee read is not enough."""

import inspect
import unittest
from unittest import mock

import frappe

from nakhoda.api.intelligence import hr
from nakhoda.intelligence.permissions import HR_AGGREGATE_ROLES


class TestHrAccess(unittest.TestCase):
	def test_employee_self_service_role_is_refused(self):
		with mock.patch.object(frappe, "get_roles", return_value=["Employee", "All", "Guest"]):
			with self.assertRaises(frappe.PermissionError):
				hr._require_hr_role()

	def test_every_hr_role_is_accepted(self):
		for role in HR_AGGREGATE_ROLES:
			with self.subTest(role=role), mock.patch.object(frappe, "get_roles", return_value=[role]):
				hr._require_hr_role()

	def test_every_aggregate_endpoint_checks_the_role(self):
		# get_hr_detail lists records through permission-aware get_list, so Frappe row rules apply; the rest are aggregates.
		endpoints = [
			(name, fn)
			for name, fn in inspect.getmembers(hr, inspect.isfunction)
			if fn.__module__ == hr.__name__ and fn in getattr(frappe, "whitelisted", []) and name != "get_hr_detail"
		]
		self.assertTrue(endpoints, "no whitelisted HR endpoints found")
		missing = [name for name, fn in endpoints if "_require_hr_role()" not in inspect.getsource(fn)]
		self.assertEqual(missing, [])
