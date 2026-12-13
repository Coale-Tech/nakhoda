# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Settings page, the business half of `Nakhoda Intelligence Settings`: who gets the executive
report, the finance parameters (tax rate, ROCE target, fixed and variable cost centres) and the
cost-structure benchmarks. They are the same fields as the Desk form, read and written here for
the Nakhoda Settings dialog.

Named `business_settings`, not `intelligence_settings`: `test_endpoint_guard` treats every module
whose dotted name starts with `nakhoda.api.intelligence` as a ported data endpoint.

Only the fields listed below can be written (unknown keys are refused), and only those fields are
written: `set_single_value` touches no other row, so a provider token the backend refreshed
meanwhile is never overwritten. Read needs read permission on the single, save needs write.
"""

from __future__ import annotations

import math
import re
from typing import Any

import frappe
from frappe import _
from frappe.utils import validate_email_address

SETTINGS = "Nakhoda Intelligence Settings"

#: field -> label. Percent fields are 0-100, ratio fields are any number from 0 up.
PERCENT_LABELS = {
	"corporate_tax_rate": "Corporate tax rate",
	"roce_target": "ROCE target",
	"marketing_pct_ideal": "Marketing cost % of revenue, ideal",
	"marketing_pct_risky": "Marketing cost % of revenue, risky",
	"training_pct_ideal": "Training and development % of revenue, ideal",
	"training_pct_risky": "Training and development % of revenue, risky",
	"incentive_pct_ideal": "Incentives and appraisals % of revenue, ideal",
	"incentive_pct_risky": "Incentives and appraisals % of revenue, risky",
	"rent_pct_ideal": "Rent % of revenue, ideal",
	"rent_pct_risky": "Rent % of revenue, risky",
	"electricity_pct_ideal": "Electricity % of revenue, ideal",
	"electricity_pct_risky": "Electricity % of revenue, risky",
}
RATIO_LABELS = {
	"gp_salary_ideal": "Gross profit / salary, ideal",
	"gp_salary_risky": "Gross profit / salary, risky",
	"np_salary_ideal": "Net profit / salary, ideal",
	"np_salary_risky": "Net profit / salary, risky",
	"fixed_cost_np_ideal": "Fixed cost / net profit, ideal",
	"fixed_cost_np_risky": "Fixed cost / net profit, risky",
	"fixed_cost_gp_ideal": "Fixed cost / gross profit, ideal",
	"fixed_cost_gp_risky": "Fixed cost / gross profit, risky",
}
NUMBER_LABELS = {**PERCENT_LABELS, **RATIO_LABELS}

#: (ideal, risky, higher is better). Profit over salary: ideal is "at least", risky is "below", so
#: ideal must not sit under risky. Costs over profit or revenue read the other way round.
PAIRS = [
	("gp_salary_ideal", "gp_salary_risky", True),
	("np_salary_ideal", "np_salary_risky", True),
	("fixed_cost_np_ideal", "fixed_cost_np_risky", False),
	("fixed_cost_gp_ideal", "fixed_cost_gp_risky", False),
	*(
		(f"{k}_pct_ideal", f"{k}_pct_risky", False)
		for k in ("marketing", "training", "incentive", "rent", "electricity")
	),
]

COST_CENTRES = ("fixed_cost_centers", "variable_cost_centers")
KEYWORDS = tuple(
	f"{k}_cost_keywords" for k in ("salary", "marketing", "training", "incentive", "rent", "electricity")
)
RECIPIENTS = "executive_report_recipients"
TEXT_FIELDS = (RECIPIENTS, *COST_CENTRES, *KEYWORDS)
FIELDS = (*NUMBER_LABELS, *TEXT_FIELDS)


def _number(raw: Any) -> float | None:
	"""A stored or submitted number; None for blank or anything that is not a finite number."""
	if raw is None or (isinstance(raw, str) and not raw.strip()):
		return None
	try:
		value = float(raw)
	except (TypeError, ValueError):
		return None
	return value if math.isfinite(value) else None


def _lines(raw: Any, separators: str = r"\n") -> list[str]:
	"""Trimmed, non-empty, de-duplicated entries in the order given."""
	seen: dict[str, str] = {}
	for part in re.split(separators, str(raw or "")):
		part = part.strip()
		if part:
			seen.setdefault(part.lower(), part)
	return list(seen.values())


def _read() -> dict[str, Any]:
	"""Raw stored values, so a field that holds nothing reads as blank, never as 0."""
	stored = frappe.db.get_singles_dict(SETTINGS)
	return {
		**{f: _number(stored.get(f)) for f in NUMBER_LABELS},
		**{f: stored.get(f) or "" for f in TEXT_FIELDS},
	}


@frappe.whitelist()
def get_settings() -> dict[str, Any]:
	frappe.has_permission(SETTINGS, "read", throw=True)
	return _read()


@frappe.whitelist(methods=["POST"])
def save_settings(values: str | dict) -> dict[str, Any]:
	"""Validate `values` (any subset of the fields, merged over what is stored), then store them.
	Every problem is reported at once; nothing is stored unless there are none."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	submitted = frappe.parse_json(values) if isinstance(values, str) else values
	if not isinstance(submitted, dict):
		frappe.throw(_("Settings must be an object of field values."))
	unknown = sorted(set(submitted) - set(FIELDS))
	if unknown:
		frappe.throw(_("These fields cannot be saved here: {0}").format(", ".join(unknown)))

	merged = {**_read(), **submitted}
	clean: dict[str, Any] = {}
	problems: list[str] = []

	for field, label in NUMBER_LABELS.items():
		value = _number(merged[field])
		if value is None:
			problems.append(_("{0} needs a number.").format(_(label)))
		elif value < 0 or (field in PERCENT_LABELS and value > 100):
			bound = _("between 0 and 100") if field in PERCENT_LABELS else _("0 or more")
			problems.append(_("{0} must be {1}.").format(_(label), bound))
		else:
			clean[field] = value

	for ideal, risky, higher_is_better in PAIRS:
		if ideal not in clean or risky not in clean:
			continue
		if clean[ideal] < clean[risky] if higher_is_better else clean[ideal] > clean[risky]:
			message = _("{0} must not be below {1}.") if higher_is_better else _("{0} must not be above {1}.")
			problems.append(message.format(_(NUMBER_LABELS[ideal]), _(NUMBER_LABELS[risky])))

	recipients = _lines(merged[RECIPIENTS], r"[,\n]")
	invalid = [r for r in recipients if not validate_email_address(r)]
	if invalid:
		problems.append(_("Not an email address: {0}").format(", ".join(invalid)))
	clean[RECIPIENTS] = "\n".join(recipients)

	for field in KEYWORDS:
		clean[field] = "\n".join(_lines(merged[field]))

	centres = {field: _lines(merged[field]) for field in COST_CENTRES}
	both = sorted(set(centres["fixed_cost_centers"]) & set(centres["variable_cost_centers"]))
	if both:
		problems.append(_("A cost center cannot be both fixed and variable: {0}").format(", ".join(both)))
	named = sorted({c for names in centres.values() for c in names})
	if named:
		cost_center = frappe.qb.DocType("Cost Center")
		known = set(
			frappe.qb.from_(cost_center)
			.select(cost_center.name)
			.where(cost_center.name.isin(named))
			.run(pluck="name")
		)
		missing = [c for c in named if c not in known]
		if missing:
			problems.append(_("No such cost center (one per line): {0}").format(", ".join(missing)))
	for field, names in centres.items():
		clean[field] = "\n".join(names)

	if problems:
		for problem in problems:
			frappe.msgprint(problem, indicator="red")
		frappe.throw(_("Settings were not saved."), frappe.ValidationError)

	frappe.db.set_single_value(SETTINGS, clean)
	return _read()
