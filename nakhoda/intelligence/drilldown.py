# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt

"""Helpers shared by the drill-down endpoints."""

from __future__ import annotations

import frappe


def permitted_count(doctype: str, filters: dict | list | None = None, or_filters: dict | list | None = None) -> int:
    """Row count of `doctype` under `filters` that the caller may read.

    The fork used `frappe.db.count`, which ignores row permissions, so a
    restricted user saw the unrestricted total beside their own rows.

    The aggregate is the dict form `{"COUNT": ...}`: frappe 16.61's
    `_validate_select_field` rejects `"count(name) as total"` strings.
    `order_by=None` skips the default sort, which an aggregate does not need."""
    rows = frappe.get_list(
        doctype,
        filters=filters,
        or_filters=or_filters,
        fields=[{"COUNT": "name", "as": "total"}],
        order_by=None,
        ignore_permissions=False,
    )
    return int(rows[0]["total"]) if rows else 0
