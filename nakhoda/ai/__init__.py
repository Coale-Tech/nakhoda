import frappe


def default_model() -> str | None:
	"""The first enabled Flow Model, or None while the site has none. Agents are declared only
	once there is one; the next migrate after a model is added syncs them."""
	return frappe.db.get_value("Flow Model", {"enabled": 1}, "name")
