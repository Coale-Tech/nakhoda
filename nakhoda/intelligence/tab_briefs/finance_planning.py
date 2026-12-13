"""Tab briefs for the Financial dashboard's planning tabs (Rule 7: server-built sentences).

``ratios`` and ``cost`` are the Ratios and Cost Structure tabs; ``cashforecast`` and
``cashflow13`` are the 90-day Cash Forecast and the 13-Week Cash Flow tabs.
"""

from . import action, brief, day, detail, fiscal_year_label, money, plural, to_float as _f

CR_GOOD, CR_WARN = 1.5, 1.0  # current-ratio cut-points
LOSS_GOOD, LOSS_WARN = 10, 25  # same loss-probability cut-points as ScenarioAnalysisTab


def _month(period: str) -> str:
    y, m = period.split("-")
    return f"{y}-{int(m):02d}"


def _chg(label: str, v) -> str:
    return f"{label} {'up' if v >= 0 else 'down'} {abs(v):g}%"


def _working(p: dict):
    w = p.get("working_capital") or {}
    cur = p.get("base_currency")
    if w.get("cash_conversion_cycle") is None or w.get("working_capital") is None:
        return None
    text = f"The cash conversion cycle is {_f(w['cash_conversion_cycle']):g} days and working capital is {money(w['working_capital'], cur)}"
    cr = w.get("current_ratio")
    if cr is not None:
        text += f" (current ratio {_f(cr):g}×"
        trend = [t for t in w.get("trends") or [] if t.get("current_ratio") is not None]
        if trend:
            low = min(trend, key=lambda t: t["current_ratio"])
            text += f", the lowest over {plural(len(trend), 'month')} was {low['current_ratio']:g}× in {_month(low['period'])}"
        text += ")"
    sev = "none" if cr is None else "low" if cr >= CR_GOOD else "medium" if cr >= CR_WARN else "high"
    # The cycle card and the liquidity strip carry the days, balances and quick ratio.
    details = []
    actions = []
    if w.get("dso") is not None and w.get("dpo") is not None and w["dso"] > w["dpo"]:
        actions.append(action(
            "Collect receivables faster",
            f"DSO is {w['dso']:g} days against DPO {w['dpo']:g}: DSO exceeds DPO by {w['dso'] - w['dpo']:.1f} days.",
        ))
    return brief(sev, text + ".", details, actions)


def _capital(p: dict):
    c = p.get("capital_planning") or {}
    cur = p.get("base_currency")
    gross = _f(c.get("total_gross_assets"))
    if gross <= 0:
        return None
    dep = _f(c.get("total_accumulated_depreciation"))
    text = f"Gross assets are {money(gross, cur)} with {money(dep, cur)} of accumulated depreciation"
    sev = "medium" if dep == 0 else "low"
    reg = c.get("register_gross_assets")
    if reg is not None and gross - _f(reg) > 0.5:
        text += f"; the asset register lists {money(reg, cur)} across {plural(c.get('asset_count') or 0, 'asset')}, {money(gross - _f(reg), cur)} less than the ledger"
        sev = "medium"
    # The strip carries the capex and its change, the table the categories and the ledger gap.
    details = []
    actions = []
    if reg is not None and gross - _f(reg) > 0.5:
        actions.append(action("Reconcile the asset register to the ledger", "The register lists fewer assets than the ledger carries.", impact=money(gross - _f(reg), cur)))
    if dep == 0:
        actions.append(action("Check depreciation schedules", "No depreciation is booked, so net book value equals gross cost."))
    return brief(sev, text + ".", details, actions)


def _scenarios(p: dict):
    s = p.get("scenario_analysis") or {}
    cur = p.get("base_currency")
    mc, be = s.get("monte_carlo") or {}, s.get("break_even") or {}
    prob = mc.get("probability_of_loss")
    if prob is None:
        return None
    sims = mc.get("simulations")
    text = f"{_f(prob):g}% of {f'{sims:,} ' if sims is not None else 'the '}simulated outcomes end in a loss"
    if be.get("revenue") is not None and be.get("margin_of_safety") is not None:
        text += f"; break-even revenue is {money(be['revenue'], cur)}, a {_f(be['margin_of_safety']):g}% margin of safety"
    sev = "low" if prob <= LOSS_GOOD else "medium" if prob <= LOSS_WARN else "high"
    # The strip and the cards carry the percentiles; the Monte Carlo view carries the volatility.
    details = []
    actions = []
    if be.get("fixed_cost_basis") == "assumed_40pct":
        actions.append(action("Configure fixed and variable costs", "Set up cost centers so break-even uses measured fixed costs, not an assumed share."))
    if prob > LOSS_GOOD and be.get("margin_of_safety") is not None:
        actions.append(action("Protect the margin of safety", "Revenue can fall by this amount before the business reaches break-even.", impact=money(_f(be.get("current_revenue")) - _f(be.get("revenue")), cur) if be.get("current_revenue") and be.get("revenue") else None))
    return brief(sev, text + ".", details, actions)


def _comparison(p: dict):
    y = (p.get("period_comparison") or {}).get("yoy") or {}
    if y.get("revenue_change") is None or y.get("net_income_change") is None:
        return None
    cur_, prior = y.get("current") or {}, y.get("prior") or {}
    text = f"{_chg('Revenue', y['revenue_change'])} and {_chg('net income', y['net_income_change'])} against {prior.get('label', 'the prior period')}"
    if cur_.get("margin") is not None and prior.get("margin") is not None:
        text += f" (net margin {cur_['margin']:g}% against {prior['margin']:g}%)"
    cur = p.get("base_currency")
    # The strip and the tables carry the revenue, expense and net income figures.
    details = []
    actions = []
    if y["revenue_change"] < 0 and cur_.get("revenue") is not None and prior.get("revenue") is not None:
        actions.append(action(
            "Explain the revenue decline",
            f"Revenue is lower while net income is {'higher' if y['net_income_change'] >= 0 else 'lower'}; find what drove each.",
            impact=money(prior["revenue"] - cur_["revenue"], cur),
        ))
    return brief("medium" if y["revenue_change"] < 0 else "low", text + ".", details, actions)


def _unit(card: dict) -> str:
    return "%" if "Margin" in card["name"] or card["name"] in ("ROA", "ROE", "ROCE") else ""


def _lower(name: str) -> str:
    """'Gross Margin' -> 'gross margin' for use mid-sentence; acronyms such as ROE and EBITDA stay upper case."""
    return " ".join(w if w.isupper() else w.lower() for w in name.split())


def _ratios(p: dict):
    # A card with no status was never compared with a benchmark: it neither passes nor falls short.
    cards = [c for c in (p.get("ratio_trends") or {}).get("ratio_cards") or [] if c.get("value") is not None and c.get("status")]
    if not cards:
        return None
    off = [c for c in cards if c.get("status") != "good"]
    text = f"{len(off)} of {plural(len(cards), 'measurable ratio')} fall short of the generic benchmark"
    pick = [c for c in off if c["name"] in ("Gross Margin", "Net Margin", "Asset Turnover") and c.get("benchmark") is not None]
    if pick:
        text += ": " + ", ".join(f"{c['name'].lower()} {c['value']:g}{u} against {c['benchmark']:g}{u}" for c in pick for u in ["%" if "Margin" in c["name"] else ""])
    sev = "high" if any(c.get("status") == "critical" for c in off) else "medium" if off else "low"
    # The strip and the benchmark bars carry each value; the action carries the gap.
    details = []
    actions = [
        action(
            f"Lift {_lower(c['name'])}",
            f"{abs(c['benchmark'] - c['value']):.1f}{'pp' if _unit(c) else 'x'} below the {c['benchmark']:g}{_unit(c)} benchmark.",
        )
        for c in sorted(off, key=lambda c: c["value"] / c["benchmark"] if c.get("benchmark") else 1)[:3] if c.get("benchmark")
    ]
    return brief(sev, text + ".", details, actions)


def _cost(p: dict):
    cs = p.get("cost_structure") or {}
    f = cs.get("figures") or {}
    cur = p.get("base_currency")
    rev, gp, net = f.get("revenue"), f.get("gross_profit"), f.get("net_profit")
    if not rev or gp is None:
        return None
    cards = cs.get("ratio_cards") or []
    graded = [c for c in cards if c.get("value") is not None]
    off = [c for c in graded if c.get("status") != "good"]
    ungraded = [c for c in cards if c.get("value") is None]
    text = f"Gross profit is {gp / rev * 100:.1f}% of revenue ({money(gp, cur)} of {money(rev, cur)})"
    if net is not None:
        text += f" and net profit is {net / rev * 100:.1f}%"
    if graded:
        text += f". {len(graded) - len(off)} of {plural(len(graded), 'graded cost ratio')} are within target"
    else:
        text += ". No cost ratio can be graded for this period"
    if ungraded:
        text += "; no data for " + ", ".join(c["name"].lower() for c in ungraded)
    sev = {"good": "low", "moderate": "medium", "risky": "high"}.get(cs.get("overall_status"), "none")

    def val(c: dict, key: str) -> str:
        return f"{c[key]:g}{c.get('unit') or ''}"

    # The cards on the tab carry each ratio's value, thresholds and status; the brief names what to do and the gap.
    details = []
    actions = [
        action(
            f"Bring {c['name'].lower()} back to target",
            f"{abs(c['value'] - c['ideal']):.1f}{'pp' if c.get('unit') == '%' else 'x'} {'below' if c['value'] < c['ideal'] else 'above'} the ideal of {val(c, 'ideal')}.",
        )
        for c in off[:3]
        if c.get("ideal") is not None
    ]
    return brief(sev, text + ".", details, actions)


def _cashforecast(p: dict):
    f = p.get("cash_forecast") or {}
    cur = p.get("base_currency")
    eop = f.get("end_of_period") or {}
    end, pess = eop.get("base"), eop.get("pessimistic")
    if end is None or f.get("current_cash") is None:
        return None
    weeks = f.get("weekly_summary") or []
    low = min(weeks, key=lambda w: w["base_balance"]) if weeks else None
    text = f"The 90-day base forecast moves cash from {money(f['current_cash'], cur)} to {money(end, cur)}"
    sev = "high" if end < 0 else "medium" if pess is not None and pess < 0 else "low"
    # The strip carries the inflows and outflows and the scenarios table carries the end positions and runways.
    details = []
    ending = ((p.get("thirteen_week_forecast") or {}).get("summary") or {}).get("ending_cash")
    if ending is not None:
        details.append(detail("13-week model", f"Ends at {money(ending, cur)}, built from open invoices by due date rather than a trend; see the 13-Week Cash Flow tab."))
    actions = []
    if end < 0 and low:
        actions.append(action("Cover the projected cash shortfall", f"Cash is at its lowest in week {low['week']} of the 90-day base forecast.", impact=money(-low["base_balance"], cur)))
    if f.get("expected_ar_inflows"):
        actions.append(action("Collect the receivables the forecast relies on", "The forecast counts them as collected; slower collection deepens the shortfall.", impact=money(f["expected_ar_inflows"], cur)))
    return brief(sev, text + ".", details, actions)


def _cashflow13(p: dict):
    t = p.get("thirteen_week_forecast") or {}
    cur = p.get("base_currency")
    s = t.get("summary") or {}
    opening = t.get("opening_balance")
    if s.get("ending_cash") is None or opening is None:
        return None
    text = f"The 13-week model opens at {money(opening, cur)} and ends at {money(s['ending_cash'], cur)}"
    low = s.get("minimum_balance")
    below = s.get("weeks_below_threshold") or 0
    if low is not None:
        text += f", with its lowest balance of {money(low, cur)} in week {s.get('minimum_balance_week')} ({day(s.get('minimum_balance_date'))})"
    sev = "high" if low is not None and low < 0 else "medium" if below else "low"
    # The strip carries the low point and the weeks below the minimum; the payroll schedule has its own card.
    details = []
    actions = []
    if low is not None and low < 0:
        actions.append(action("Cover the 13-week cash gap", "Cover it before that week to keep every balance at or above zero.", impact=money(-low, cur)))
    return brief(sev, text + ".", details, actions)


def briefs(p: dict) -> dict:
    out = {}
    for tab, fn in (
        ("working", _working),
        ("capital", _capital),
        ("scenarios", _scenarios),
        ("comparison", _comparison),
        ("ratios", _ratios),
        ("cost", _cost),
        ("cashforecast", _cashforecast),
        ("cashflow13", _cashflow13),
    ):
        b = fn(p)
        if b:
            out[tab] = b
    return out


# Lazy tabs: each endpoint returns its own payload, so the brief rides that response.
_RAG = {"green": "low", "amber": "medium", "red": "high"}
BUDGET_HIGH, BUDGET_MED = 20, 10  # |variance %|


def lazy_budget(p: dict):
    cur = p.get("base_currency")
    info = p.get("period_info") or {}
    if p.get("has_budget") is False:
        return brief("medium", f"No submitted Budget exists for {fiscal_year_label(info.get('fiscal_year'))}; variance cannot be computed.")
    s = p.get("summary") or {}
    if s.get("total_budget") is None or s.get("variance_percentage") is None:
        return None
    # Income above plan or spend below plan is favourable and must not read as a warning: judge the overspent lines only.
    adverse, budget = s.get("adverse_variance"), _f(s["total_budget"])
    v = _f(adverse) * 100 / abs(budget) if adverse is not None and budget else abs(_f(s["variance_percentage"]))
    sev = "high" if v > BUDGET_HIGH else "medium" if v > BUDGET_MED else "low"
    # The strip carries the actual, the budget to date and the utilisation.
    return brief(
        sev,
        f"Budget to date of {money(s['total_budget'], cur)} shows a variance of {money(s.get('total_variance'), cur)} ({_f(s['variance_percentage']):g}%).",
    )


def lazy_beoverview(p: dict):
    cur = p.get("base_currency")
    if p.get("configured") is False:
        return brief(
            "none",
            "Break-even is not configured: no fixed or variable cost centers are set up.",
            actions=[action("Configure fixed and variable costs", "Break-even revenue and the revenue-against-cost curve need them.")],
        )
    if p.get("be_revenue") is None or p.get("actual_revenue") is None:
        return None
    text = f"Break-even revenue is {money(p['be_revenue'], cur)} against {money(p['actual_revenue'], cur)} actual"
    if p.get("safety_margin") is not None:
        text += f", a {_f(p['safety_margin']):g}% safety margin"
    return brief(_RAG.get((p.get("rag") or "").lower(), "none"), text + ".")
