"""Server-computed tab headlines (Rule 7).

One sentence and one severity per tab, built from the payload a dashboard has
already computed. No query, no scan, no endpoint: the 2 vCPU budget is untouched.
The client renders the string and never rebuilds it.

Each dashboard module exposes ``briefs(payload) -> {tab_id: brief(...)}``.
"""

from __future__ import annotations

import importlib
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import frappe

# cached_run key prefix (text before the first ":") -> module in this package.
MODULES = {
    "insights_ml_sales_intelligence": "revenue",
    "insights_ml_customer_intelligence": "customer",
    "insights_ml_financial_intelligence": "finance_actuals",
    "insights_ml_strategic_finance_intelligence": "finance_planning",
    "insights_ml_strategic_finance_period": "finance_planning",
    "insights_ml_inventory_intelligence": "inventory",
    "insights_ml_procurement_intelligence": "procurement",
    "insights_ml_risk_intelligence": "risk",
    "insights_ml_tax_intelligence": "tax",
    "insights_ml_hr_overview": "hr",
    "insights_ml_marketing_overview": "marketing",
    "insights_ml_manufacturing_overview": "manufacturing",
}



def brief(severity: str, headline: str, details: list | None = None, actions: list | None = None) -> dict:
    """One tab verdict.

    ``details``: ``[{label, text}]``, the short "why" lines under the headline.
    ``actions``: ``[{title, text, impact?, owner?}]``, ranked, rendered as the Actions card.
    Every number in these strings must come from the payload (no invented figures).
    """
    out = {"severity": severity, "headline": headline}
    if details:
        out["details"] = details
    if actions:
        out["actions"] = actions
    return out


def detail(label: str, text: str) -> dict:
    return {"label": label, "text": text}


def action(title: str, text: str, impact: str | None = None, owner: str | None = None) -> dict:
    return {"title": title, "text": text, "impact": impact, "owner": owner}


_SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "KES": "Ksh\u00a0"}


def money(value: Any, currency: str | None, decimals: int = 0) -> str:
    """Money in the currency's standard format, 0 decimals unless asked. Mirrors the client `formatMoney`:
    `₹34,69,659` (INR groups in lakh and crore), `$3,469,659`, `ZMW 3,469,659`; the sign leads."""
    if value is None:
        return "-"
    n = Decimal(str(value)).copy_abs().quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    whole, _, frac = f"{n:f}".partition(".")
    if currency == "INR" and len(whole) > 3:
        whole = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", whole[:-3]) + "," + whole[-3:]
    else:
        whole = f"{int(whole):,}"
    unit = _SYMBOLS.get(currency or "") or (f"{currency}\u00a0" if currency else "")
    # Word joiner after the sign: without it a line can end on "-" and leave the amount on the next line.
    sign = "-\u2060" if value < 0 and n else ""
    return f"{sign}{unit}{whole}{'.' + frac if frac else ''}"


def group_label(name: Any) -> str:
    """An item group name as prose: master data can carry "Food & Beverages , Cleaning"; drop the space before the comma."""
    return re.sub(r"\s+([,;])", r"\1", " ".join(str(name or "").split()))


def plural(n: int, singular: str, plural_form: str | None = None) -> str:
    return f"{n:,} {singular if n == 1 else plural_form or singular + 's'}"


def fiscal_year_label(name: Any) -> str:
    """'2627' / '2026-2027' / '2026-27' -> 'FY 2026-27'; anything else is shown as 'FY <name>'."""
    raw = str(name or "").strip()
    if not raw:
        return "the current fiscal year"
    m = re.fullmatch(r"(\d{2})(\d{2})", raw) or re.fullmatch(r"20(\d{2})\s*[-/]\s*(?:20)?(\d{2})", raw)
    # '2627' is two consecutive years; a bare year such as '2026' is not.
    if m and (int(m.group(1)) + 1) % 100 == int(m.group(2)):
        return f"FY 20{m.group(1)}-{m.group(2)}"
    return f"FY {raw}"


def days(n: Any) -> str:
    """'1 day' / '2.5 days': a duration with the right unit (``plural`` is for counts)."""
    n = to_float(n)
    return f"{n:g} {'day' if n == 1 else 'days'}"


def to_float(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def day(value: Any) -> str:
    """ISO date (a pandas Timestamp's time part is ignored) as "2026-10-24", like the page. Unparseable input passes through."""
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return str(value)


def _safe(fn, payload: dict, label: str) -> Any:
    try:
        return fn(payload)
    except Exception:
        # A headline bug must never blank a dashboard. Logger, not Error Log:
        # that table is already the largest on this site.
        frappe.logger("nakhoda.tab_briefs").exception(label)
        return None


def attach(cache_key: str, result: Any) -> Any:
    """Add ``tab_briefs`` to a cached dashboard payload (enveloped or not)."""
    module = MODULES.get(cache_key.split(":", 1)[0])
    if not module or not isinstance(result, dict) or result.get("status") != "success":
        return result
    payload = result["data"] if isinstance(result.get("data"), dict) else result
    briefs = _safe(
        lambda p: importlib.import_module(f"{__name__}.{module}").briefs(p), payload, cache_key
    )
    if briefs is not None:
        payload["tab_briefs"] = briefs
    return result


def attach_lazy(result: Any, fn, label: str) -> Any:
    """Add ``brief`` to a lazily-loaded tab endpoint's own response."""
    if isinstance(result, dict) and result.get("status") == "success":
        target = result["data"] if isinstance(result.get("data"), dict) else result
        found = _safe(fn, target, label)
        if found is not None:
            target["brief"] = found
    return result
