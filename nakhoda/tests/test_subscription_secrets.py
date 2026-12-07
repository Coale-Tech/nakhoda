"""Subscription tokens are Password fields: stored encrypted, never in `tabSingles` in the clear.

Needs a site: `bench --site <site> run-tests --app nakhoda --module nakhoda.tests.test_subscription_secrets`.
`_persist` commits, so each test disconnects on the way out.
"""

import frappe

from nakhoda.agent import chatgpt_subscription_auth as chatgpt
from nakhoda.agent import kimi_subscription_auth as kimi

try:  # frappe >=16
	from frappe.tests import IntegrationTestCase as SiteTestCase
except ImportError:  # frappe 15
	from frappe.tests.utils import FrappeTestCase as SiteTestCase

DOCTYPE = "Nakhoda Settings"


def _stored(fieldname):
	auth = frappe.db.sql(
		"select password from __Auth where doctype=%s and name=%s and fieldname=%s",
		(DOCTYPE, DOCTYPE, fieldname),
	)
	single = frappe.db.sql("select value from tabSingles where doctype=%s and field=%s", (DOCTYPE, fieldname))
	return (auth[0][0] if auth else None), (single[0][0] if single else None)


class Secrets(SiteTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(chatgpt.disconnect_chatgpt)
		self.addCleanup(kimi.disconnect_kimi)

	def test_chatgpt_tokens_are_encrypted_at_rest_and_clear_on_disconnect(self):
		chatgpt._persist({"access_token": "AT-clear-1", "refresh_token": "RT-clear-1"})
		for field, secret in (
			("chatgpt_oauth_access_token", "AT-clear-1"),
			("chatgpt_oauth_refresh_token", "RT-clear-1"),
		):
			auth, single = _stored(field)
			self.assertNotIn(secret, auth)
			self.assertNotEqual(single, secret)
		self.assertEqual(chatgpt.get_access_token(), "AT-clear-1")

		chatgpt.disconnect_chatgpt()
		self.assertEqual(_stored("chatgpt_oauth_access_token"), (None, ""))
		self.assertIsNone(chatgpt.get_access_token())

	def test_kimi_tokens_are_encrypted_at_rest(self):
		kimi._persist({"access_token": "AT-clear-2", "refresh_token": "RT-clear-2"})
		for field, secret in (
			("kimi_oauth_access_token", "AT-clear-2"),
			("kimi_oauth_refresh_token", "RT-clear-2"),
		):
			auth, single = _stored(field)
			self.assertNotIn(secret, auth)
			self.assertNotEqual(single, secret)
