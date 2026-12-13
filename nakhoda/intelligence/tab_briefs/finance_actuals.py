"""Tab briefs for the Financial dashboard's actuals tabs (Rule 7: server-built sentences)."""

from nakhoda.intelligence.shared_metrics import cash_runway_severity

from . import action, brief, day, detail, money, plural, to_float as _f

LOOKBACK_MONTHS = 6
DUE_SOON_DAYS = 7
DSO_GOOD, DSO_WARN = 30, 60  # same cut-points as the Overview DSO badge in the Vue


def _month(period: str) -> str:
    y, m = period.split("-")
    return f"{y}-{int(m):02d}"


def _overview(p: dict):
    """The Overview verdict, in words only: the profit and cash figures sit in the KPI strip, so the sentence names the state, not the numbers."""
    period = (p.get("overview") or {}).get("period") or {}
    c = p.get("cash_flow") or {}
    if period.get("profit") is None or not period.get("start") or not period.get("end"):
        return None
    loss = _f(period["profit"]) < 0
    liquid, runway = c.get("liquid_cash"), c.get("runway_months")
    cash_sev = c.get("runway_severity") or ("none" if liquid is None else cash_runway_severity(liquid, runway))
    overdrawn = liquid is not None and _f(liquid) <= 0
    short = not overdrawn and runway is not None and 0 < _f(runway) < 3
    text = f"From {day(period['start'])} to {day(period['end'])} the business made a {'loss' if loss else 'profit'}"
    if overdrawn or short:
        text += f"{' and' if loss else ', but'} liquid cash is {'overdrawn' if overdrawn else 'running short'}"
    sev = cash_sev if cash_sev in ("critical", "high") else "medium" if loss or cash_sev == "medium" else "low"
    return brief(sev, text + ".")


def _cashflow(p: dict):
    c = p.get("cash_flow") or {}
    cur = p.get("base_currency")
    if c.get("liquid_cash") is None:
        return None
    liquid = _f(c["liquid_cash"])
    text = f"Liquid cash is {money(liquid, cur)}"
    if c.get("fd_balance"):
        text += f" with {money(c['fd_balance'], cur)} held in fixed deposits"
    done = [m for m in c.get("monthly_cash_movement") or [] if m["period"] < (c.get("as_of") or "9999")[:7]]
    recent = done[-LOOKBACK_MONTHS:]
    if recent:
        neg = [m for m in recent if _f(m["net"]) < 0]
        text += f". Net cash fell in {len(neg)} of the last {plural(len(recent), 'complete month')}"
        if neg:
            worst = min(neg, key=lambda m: m["net"])
            text += f", the largest fall in {_month(worst['period'])} ({money(worst['net'], cur)})"
    sev = c.get("runway_severity") or cash_runway_severity(liquid, c.get("runway_months"))
    # Bank, cash and deposit balances sit in the Cash position strip and "Where it is held", so no detail repeats them.
    details = []
    if c.get("avg_monthly_inflow") is not None and c.get("avg_monthly_outflow") is not None and c.get("net_burn_rate") is not None:
        details.append(detail(
            "Average month",
            f"Payment Entries in {money(c['avg_monthly_inflow'], cur)}, out {money(c['avg_monthly_outflow'], cur)} (journal-posted movements not included); "
            f"net cash movement on the ledger {money(-_f(c['net_burn_rate']), cur)} (6 complete months).",
        ))
    actions = []
    if liquid < 0:
        actions.append(action(
            "Close the liquid cash gap",
            "Bank and cash on hand are overdrawn; cover them from the deposits or other funding.",
            impact=money(-liquid, cur),
        ))
    return brief(sev, text + ".", details, actions)


def _receivables(p: dict):
    r = p.get("receivables") or {}
    cur = p.get("base_currency")
    total = _f(r.get("total_outstanding"))
    buckets = [b for b in r.get("aging_buckets") or [] if _f(b.get("amount")) > 0]
    if total <= 0 or not buckets:
        return None
    big = max(buckets, key=lambda b: b["amount"])
    text = f"{money(total, cur)} is outstanding across {plural(r.get('invoice_count') or 0, 'invoice')}"
    if r.get("avg_open_receivable_age_days") is not None:
        text += f", open for {_f(r['avg_open_receivable_age_days']):.1f} days on average"
    text += f". The largest bucket, {big['bucket']}, holds {money(big['amount'], cur)} ({_f(big['amount']) * 100 / total:.1f}% of receivables)."
    dso = r.get("current_dso")
    if dso is None:
        sev = "none"
    else:
        sev = "low" if dso <= DSO_GOOD else "medium" if dso <= DSO_WARN else "high"
    # The aging buckets sit in the chart and table below, so the brief does not list them again.
    details = []
    if dso is not None:
        details.append(detail("Collection speed", f"DSO is {dso:g} days on 12 months of sales" + (f" and overdue invoices average {r['avg_overdue_days']:g} days late." if r.get("avg_overdue_days") is not None else ".")))
    late = sorted(r.get("overdue_customers") or [], key=lambda c: -_f(c.get("total_outstanding")))
    actions = []
    if late:
        top = late[:3]
        actions.append(action(
            "Collect from the largest overdue customers",
            f"Start with {', '.join(c['customer_name'] for c in top)}; the oldest of their invoices is {plural(max(c['max_overdue_days'] for c in top), 'day')} late.",
            impact=money(sum(_f(c["total_outstanding"]) for c in top), cur),
        ))
    return brief(sev, text, details, actions)


def _payables(p: dict):
    pay = p.get("payables") or {}
    cur = p.get("base_currency")
    if pay.get("total_outstanding") is None:
        return None
    soon = [u for u in pay.get("upcoming_payments") or [] if 0 <= _f(u.get("days_until_due")) <= DUE_SOON_DAYS]
    liquid = (p.get("cash_flow") or {}).get("liquid_cash")
    # DPO, invoice age, the schedule and the largest supplier already show in the strip, the schedule table and the Concentration card.
    details = []
    sched = pay.get("payment_schedule") or []
    actions = []
    overdue = next((x for x in sched if x.get("period") == "Overdue"), None)
    if overdue and overdue.get("amount"):
        actions.append(action("Agree a plan for overdue payables", f"{plural(overdue['count'], 'invoice')} are past their due date.", impact=money(overdue["amount"], cur)))
    if not soon:
        # Overdue bills are the larger exposure; "none due soon" alone would read as a clean payables book.
        late = f" {money(overdue['amount'], cur)} is already overdue." if overdue and overdue.get("amount") else ""
        return brief("medium" if late else "none", f"{money(pay['total_outstanding'], cur)} is outstanding across {plural(pay.get('invoice_count') or 0, 'invoice')}; none falls due in the next {DUE_SOON_DAYS} days.{late}", details, actions)
    due = sum(_f(u["outstanding_amount"]) for u in soon)
    first = min(soon, key=lambda u: u["days_until_due"])
    first_due = day(first["due_date"])
    text = f"{plural(len(soon), 'invoice')} totalling {money(due, cur)} fall due within {DUE_SOON_DAYS} days, the first being {first['name']} ({money(first['outstanding_amount'], cur)}) on {first_due}"
    actions.insert(0, action(f"Pay or schedule invoices due within {DUE_SOON_DAYS} days", f"{plural(len(soon), 'invoice')} fall due, the first on {first_due}.", impact=money(due, cur)))
    if liquid is None:
        return brief("medium", text + ".", details, actions)
    sev = "high" if due > _f(liquid) else "medium"
    return brief(sev, text + f", against liquid cash of {money(liquid, cur)}.", details, actions)


def _forex(p: dict):
    fx = p.get("forex")
    if fx is None:
        return None
    cur = p.get("base_currency")
    trend = fx.get("realized_forex_trend") or []
    realised = sum(_f(r.get("forex_gain")) - _f(r.get("forex_loss")) for r in trend)
    tail = f" Realised forex nets {money(realised, cur)} over the last 12 months ({plural(len(trend), 'month')} with entries)." if trend else ""
    rows = fx.get("exposure_summary") or []
    if not rows:
        return brief(
            "none",
            f"No foreign currency exposure: no open invoice is outside {cur}.{tail}",
            [],
            [],
        )
    net = _f(fx.get("net_exposure_base"))
    risky = fx.get("at_risk_invoices") or []
    text = f"Net foreign currency exposure is {money(net, cur)} across {plural(len(rows), 'currency', 'currencies')}."
    actions = []
    if risky:
        text += f" {plural(len(risky), 'foreign currency invoice')} at risk."
        actions.append(action("Review at-risk foreign currency invoices", f"{plural(len(risky), 'invoice')} flagged in the payload."))
    return brief("medium" if risky else "low", text + tail, [], actions)


def briefs(p: dict) -> dict:
    out = {}
    for tab, fn in (("overview", _overview), ("cashflow", _cashflow), ("receivables", _receivables), ("payables", _payables), ("forex", _forex)):
        b = fn(p)
        if b:
            out[tab] = b
    return out
