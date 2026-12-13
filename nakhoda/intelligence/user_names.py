"""Display names for user ids (emails) that reach a dashboard row.

A lead owner, task assignee or record creator is stored as a User id, which is an
email. Every surface that prints one calls :func:`full_names` once for the ids on
the payload and shows the name; the raw id stays under a separate key where a row
key, link or filter needs it.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

import frappe


def _fetch(ids: list[str]) -> list[tuple[str, str | None]]:
    User = frappe.qb.DocType("User")
    return frappe.qb.from_(User).select(User.name, User.full_name).where(User.name.isin(ids)).run(as_dict=False)


def full_names(ids: Iterable[str | None]) -> dict[str, str]:
    """``{id: label}`` for every non-empty id, from one ``User`` query.

    A user with no full name, an id that is not a User and a label such as
    "Unassigned" keep the id as given. Two ids that resolve to the same full name
    get their email local part appended so no two rows read alike.
    """
    wanted = sorted({str(i) for i in ids if i})
    if not wanted:
        return {}
    named = {name: (full or "").strip() for name, full in _fetch(wanted)}
    taken = Counter(n for n in named.values() if n)
    out = {}
    for i in wanted:
        full = named.get(i)
        if not full:
            out[i] = i
        elif taken[full] > 1:
            out[i] = f"{full} ({i.split('@')[0]})"
        else:
            out[i] = full
    return out
