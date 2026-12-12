"""
Board-Ready Presentation Mode Service

This service provides comprehensive presentation capabilities for intelligence dashboards including:
- Executive summary generation for board presentations  
- PowerPoint-ready formatting and layouts
- Full-screen presentation mode toggle
- Key metrics highlighting and visualization
- Professional board-ready styling
- Export capabilities for multiple formats
- Cross-dashboard presentation consistency

Author: AI Assistant
Version: 1.0.0
"""

import frappe
from frappe import _
from typing import Dict, List, Any
import logging

logger = logging.getLogger(__name__)

# Names as the sidebar shows them, so a deck says what the page says.
_SIDEBAR_LABELS = {
    "executive": "Overview", "revenue-customers": "Revenue & Customers", "financial": "Finance", "tax": "Tax",
    "procurement": "Procurement", "price": "Pricing", "inventory": "Inventory", "manufacturing": "Manufacturing",
    "marketing": "Marketing & CRM", "hr": "People", "esg": "Sustainability", "risk": "Risk",
    "machine_learning": "Machine Learning",
}
_DOMAIN_LABELS = {
    "financial": "Finance", "sales": "Sales", "customer": "Customers", "operations": "Operations",
    "risk": "Risk", "hr": "People", "manufacturing": "Manufacturing",
}
# Documents behind the executive KPI blocks (`executive_intelligence._DEPARTMENT_DOCTYPE`).
_EXECUTIVE_SOURCES = ["GL Entry", "Sales Invoice", "Stock Ledger Entry", "Purchase Order", "Employee", "Work Order"]
# Dashboards whose endpoint takes no period (`price`, `machine_learning`) or ignores it (`risk`, `esg`):
# the deck still states the range asked for, and says the figures were not cut to it.
_PERIOD_UNFILTERED = {"price", "machine_learning", "risk", "esg"}


class PresentationModeService:
    """
    Service for generating board-ready presentations from intelligence dashboards
    
    Features:
    - Executive summary generation
    - PowerPoint export functionality  
    - Full-screen presentation views
    - Professional formatting
    - Cross-dashboard consistency
    """
    
    def __init__(self):
        """Initialize Presentation Mode Service"""
        self.service_name = "Board Presentation Service"
        
        self.templates = {
            "executive": "executive_summary_template",
            "detailed": "detailed_analysis_template", 
            "comparison": "comparison_template",
            "trend": "trend_analysis_template"
        }
        
        self.slide_layouts = {
            "title": {"title_size": "2xl", "content_cols": 1},
            "overview": {"title_size": "xl", "content_cols": 2},
            "metrics": {"title_size": "lg", "content_cols": 3},
            "chart": {"title_size": "lg", "content_cols": 1},
            "table": {"title_size": "lg", "content_cols": 1}
        }
    
    def generate_presentation_data(self, dashboard_type: str, dashboard_data: Dict,
                                   presentation_type: str = "executive") -> Dict[str, Any]:
        """
        Generate presentation data for any intelligence dashboard.

        Every deck follows one message spine: title, agenda, situation (problem and question),
        the evidence slides, then the decisions. Each slide carries the key message that its
        content proves, its sources and the retrieval time. Everything on a slide is derived
        from `dashboard_data`; where the data has no owner or date the slide says so.

        Args:
            dashboard_type: Type of dashboard (executive, financial, hr, etc.)
            dashboard_data: Raw dashboard data
            presentation_type: executive | detailed | comparison
        """
        try:
            logger.info(f"Generating {presentation_type} presentation for {dashboard_type} dashboard")

            # Most nakhoda.api.intelligence.* payloads do not nest data under
            # 'summary' / 'alerts' / 'recommendations'; alias each real shape onto them.
            dashboard_data = self._normalize_dashboard_data(dashboard_type, dashboard_data)
            ctx = self._context(dashboard_type, dashboard_data, presentation_type)

            builders = {
                "executive": self._generate_executive_slides,
                "detailed": self._generate_detailed_slides,
                "comparison": self._generate_comparison_slides,
            }
            slides = self._finish_slides(builders.get(presentation_type, self._generate_executive_slides)(dashboard_data, ctx), ctx)

            return {
                "metadata": {
                    "dashboard_type": dashboard_type,
                    "presentation_type": presentation_type,
                    "generated_at": frappe.utils.now(),
                    "retrieved_at": ctx["retrieved"],
                    "total_slides": len(slides),
                    "company": ctx["company"],
                    "currency": ctx["currency"],
                    "period": ctx["period"],
                    "sources": ctx["sources"],
                },
                "slides": slides,
                "export_options": self._get_export_options(),
                "presentation_settings": self._get_presentation_settings()
            }

        except frappe.ValidationError:
            raise
        except Exception as e:
            logger.error(f"Error generating presentation data: {e}")
            frappe.log_error(f"Presentation Generation Error: {str(e)}", "Board Presentation Service")
            raise

    # ------------------------------------------------------------------
    # Context, formatting
    # ------------------------------------------------------------------

    def _context(self, dashboard_type: str, data: Dict, presentation_type: str) -> Dict[str, Any]:
        """Who, what, when and where from, taken from the payload rather than the clock."""
        retrieved = str(data.get("generated_at") or frappe.utils.now())
        try:
            from nakhoda.intelligence.permissions import permitted_company

            company = data.get("company") or permitted_company(None)
        except Exception:
            company = data.get("company") or frappe.db.get_default("Company")
        currency = data.get("currency")
        if not currency:
            try:
                from nakhoda.intelligence.ibis_source import base_currency

                currency = base_currency(company)
            except Exception:
                currency = frappe.db.get_default("currency") or ""
        label = _SIDEBAR_LABELS.get(dashboard_type, dashboard_type.replace("_", " ").title())
        sources = _EXECUTIVE_SOURCES if dashboard_type == "executive" else [f"Nakhoda {label} dashboard"]
        return {
            "dashboard_type": dashboard_type,
            "label": label,
            "deck": {"executive": "Executive summary", "detailed": "Detailed analysis", "comparison": "Comparison to target and plan"}.get(presentation_type, "Executive summary"),
            "company": company or "",
            "currency": currency or "",
            "retrieved": retrieved,
            "period": self._period_text(data, retrieved, dashboard_type),
            "sources": sources,
        }

    @staticmethod
    def _period_text(data: Dict, retrieved: str, dashboard_type: str = "") -> str:
        """The window the figures cover, as ISO dates. When the data states none, the range the reader
        asked for (`requested_period`, set by the deck's period selector), else the retrieval date."""
        start, end = data.get("period_start"), data.get("period_end")
        period = data.get("period")
        if not (start and end) and isinstance(period, dict):
            start = period.get("start") or period.get("start_date") or period.get("from")
            end = period.get("end") or period.get("end_date") or period.get("to")
        if start and end:
            return f"{str(start)[:10]}..{str(end)[:10]}"
        if isinstance(period, str) and period:
            if period.startswith("custom:") and len(period.split(":")) == 3:
                return "..".join(period.split(":")[1:])
            if period.upper() in ("MTD", "QTD", "YTD"):
                try:
                    from nakhoda.intelligence.hr_intelligence import _period_start_date

                    return f"{_period_start_date(period.upper())}..{frappe.utils.today()}"
                except Exception:
                    pass
        requested = data.get("requested_period")
        if isinstance(requested, dict) and requested.get("start") and requested.get("end"):
            text = f"{str(requested['start'])[:10]}..{str(requested['end'])[:10]}"
            return f"{text} (requested; not filtered by period)" if dashboard_type in _PERIOD_UNFILTERED else f"{text} (requested)"
        if isinstance(period, str) and period:
            return period
        return f"as of {retrieved[:10]}"

    @staticmethod
    def _scale(max_abs: float) -> tuple:
        for div, prefix in ((1e9, "bn"), (1e6, "m"), (1e3, "k")):
            if max_abs >= div:
                return div, prefix
        return 1.0, ""

    @staticmethod
    def _money(value: float, currency: str) -> str:
        """The currency's standard format, same as the dashboards: `₹34,69,659`, `$3,469,659`."""
        from .tab_briefs import money

        return money(value, currency)

    @staticmethod
    def _signed(value: float, unit: str = "%") -> str:
        return f"{value:+.1f} {unit}" if unit == "pp" else f"{value:+.1f}{unit}"

    # ------------------------------------------------------------------
    # Slide assembly
    # ------------------------------------------------------------------

    def _slide(self, kind: str, section: str, key_message: str, content: Dict, **extra: Any) -> Dict[str, Any]:
        return {"type": kind, "layout": self.slide_layouts.get(kind, {}), "section": section,
                "key_message": key_message, "content": content, **extra}

    def _finish_slides(self, slides: List[Dict[str, Any]], ctx: Dict) -> List[Dict[str, Any]]:
        """Number the slides, fill the agenda from their titles, and stamp who/what/when and source on each."""
        for i, slide in enumerate(slides, 1):
            slide["id"] = i
            slide["sources"] = ctx["sources"]
            slide["retrieved"] = ctx["retrieved"]
            slide["period"] = slide.get("period") or ctx["period"]
            parts = [ctx["company"], slide.pop("measure", None), slide["period"]]
            slide["byline"] = " | ".join(p for p in parts if p)
        for slide in slides:
            if slide["type"] == "agenda":
                slide["content"]["items"] = [
                    {"number": s["id"], "title": s["content"]["title"]} for s in slides if s["id"] > slide["id"]
                ]
        return slides

    def _build_spine(self, data: Dict, ctx: Dict, metrics: List[Dict], body: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        message = self._headline(metrics, data, ctx)
        off = self._off_target(metrics)
        title = self._slide("title", "Introduction", message, {
            "title": f"{ctx['label']} board pack",
            "subtitle": ctx["deck"],
            "company": ctx["company"],
            "period": ctx["period"],
        })
        agenda = self._slide("agenda", "Introduction", message, {"title": "Agenda", "items": []})
        situation = self._slide("situation", "Situation", message, {
            "title": "Situation, problem and question",
            "rows": self._situation_rows(metrics, off, data, ctx),
        })
        decisions = self._slide("decisions", "Decisions", message, {
            "title": "Decisions and next steps",
            "decisions": self._decisions(data, off),
            "empty_text": "No decision is required on this data.",
        })
        return [title, agenda, situation, *body, decisions]

    def _generate_executive_slides(self, data: Dict, ctx: Dict) -> List[Dict[str, Any]]:
        """Spine plus the key measures and whatever charts the payload can support."""
        metrics = self._all_metrics(data, ctx)
        ranked = self._rank_metrics(metrics)[:6]
        has_target = any(m.get("target") is not None for m in ranked)
        body: List[Dict[str, Any]] = []
        if ranked:
            body.append(self._slide("overview", "Results", self._headline(metrics, data, ctx), {
                "title": "Key measures against target" if has_target else "Key measures",
                "metrics": ranked,
                "layout": "metrics_grid",
                "footnote": "ΔPL is the difference to target, in % of target (percentage points for rates)." if has_target else "",
            }, measure="Key measures, latest values"))
        for build in (self._revenue_slide, self._department_slide, self._variance_trend_slide):
            slide = build(data, ctx)
            if slide:
                body.append(slide)
        return self._build_spine(data, ctx, metrics, body)

    def _generate_detailed_slides(self, data: Dict, ctx: Dict) -> List[Dict[str, Any]]:
        """Executive slides, then the departmental table and plan-versus-actual chart where the data has them."""
        slides = self._generate_executive_slides(data, ctx)
        extra = [s for s in (self._departmental_slide(data, ctx), self._plan_actual_slide(data, ctx)) if s]
        slides[-1:-1] = extra
        return slides

    def _generate_comparison_slides(self, data: Dict, ctx: Dict) -> List[Dict[str, Any]]:
        """Actual against target (KPI dashboards) or plan (variance dashboards). Refuses when the data holds neither."""
        metrics = self._all_metrics(data, ctx)
        body = [s for s in (self._target_slide(metrics, ctx), self._plan_actual_slide(data, ctx), self._departmental_slide(data, ctx)) if s]
        if not body:
            frappe.throw(_("This dashboard's data has no targets or plan figures, so there is nothing to compare."))
        return self._build_spine(data, ctx, metrics, body)

    # ------------------------------------------------------------------
    # Normalisation
    # ------------------------------------------------------------------

    def _normalize_dashboard_data(self, dashboard_type: str, data: Dict) -> Dict[str, Any]:
        """Alias each dashboard's real `nakhoda.api.intelligence.*` payload shape onto the
        generic `summary` / `alerts` / `recommendations` keys the extraction methods read,
        without mutating the caller's dict. The executive payload is read through `kpis`
        directly, so it gets no `summary`.
        """
        if not isinstance(data, dict):
            return data
        data = dict(data)  # shallow copy -- do not mutate the caller's dict

        # dashboard_type -> key holding the block whose numeric fields become the KPI slide's `summary`.
        summary_source_key = {
            "financial": "overview",
            "hr": "headcount_metrics",
            "risk": "overview",
            "manufacturing": "production_metrics",
            "marketing": "kpis",
            "procurement": "spend_overview",
            "inventory": "stock_overview",
            "revenue-customers": "summary",  # sales_intelligence already nests one
        }

        if dashboard_type != "executive":
            source_key = summary_source_key.get(dashboard_type)
            block = data.get(source_key) if source_key else None
            if isinstance(block, dict) and "summary" not in data:
                data["summary"] = {k: v for k, v in block.items() if isinstance(v, (int, float))}

        # Tax has no 'summary'/'overview' block -- its headline numbers are flat scalars at the top level.
        if dashboard_type == "tax" and "summary" not in data:
            data["summary"] = {
                k: v for k in ("net_gst", "effective_tax_rate", "compliance_score")
                if isinstance((v := data.get(k)), (int, float))
            }

        # alerts: risk nests its list under 'overview'.
        if not data.get("alerts") and isinstance(data.get("overview"), dict):
            nested_alerts = data["overview"].get("alerts")
            if isinstance(nested_alerts, list):
                data["alerts"] = nested_alerts

        return data

    # ------------------------------------------------------------------
    # Metrics
    # ------------------------------------------------------------------

    def _metric(self, key: str, kpi: Dict, ctx: Dict, domain: str | None = None) -> Dict[str, Any]:
        """One figure with its target and signed variance, only when the KPI states a usable target."""
        value, fmt = kpi["value"], kpi.get("format")
        direction, target = kpi.get("direction"), kpi.get("target")
        out: Dict[str, Any] = {
            "key": key,
            "domain": domain,
            "label": kpi.get("label") or key.replace("_", " ").title(),
            "value": value,
            "formatted_value": self._format_metric_value(value, key, fmt, ctx["currency"]),
        }
        if isinstance(target, (int, float)) and target != 0 and direction in ("higher_is_better", "lower_is_better"):
            delta = value - target
            rel = delta / abs(target) * 100
            sign = 1 if direction == "higher_is_better" else -1
            out.update({
                "target": target,
                "formatted_target": self._format_metric_value(target, key, fmt, ctx["currency"]),
                "rag": kpi.get("rag_status"),
                "formatted_variance": self._signed(delta, "pp") if fmt == "percentage" else self._signed(rel),
                "favourable": None if delta == 0 else (delta > 0) == (sign > 0),
                "relative_good": round(rel * sign, 1),
            })
        return out

    def _all_metrics(self, data: Dict, ctx: Dict) -> List[Dict[str, Any]]:
        """Every numeric figure the payload carries: executive KPIs, else the aliased `summary`."""
        metrics: List[Dict[str, Any]] = []
        try:
            if isinstance(data.get("kpis"), dict) and ctx["dashboard_type"] == "executive":
                for domain, block in data["kpis"].items():
                    if not isinstance(block, dict):
                        continue
                    for key, kpi in block.items():
                        if isinstance(kpi, dict) and isinstance(kpi.get("value"), (int, float)):
                            metrics.append(self._metric(key, kpi, ctx, domain))
            else:
                for key, value in (data.get("summary") or {}).items():
                    if isinstance(value, (int, float)):
                        metrics.append(self._metric(key, {"value": value}, ctx))
        except Exception as e:
            logger.error(f"Error extracting key metrics: {e}")
        return metrics

    @staticmethod
    def _rank_metrics(metrics: List[Dict]) -> List[Dict]:
        """Off-target figures first (red, amber), then on-target, then figures without a target."""
        def order(m: Dict) -> int:
            if m.get("target") is None:
                return 3
            return {"red": 0, "amber": 1}.get(m.get("rag"), 2)

        return sorted(metrics, key=order)

    @staticmethod
    def _off_target(metrics: List[Dict]) -> List[Dict]:
        off = [m for m in metrics if m.get("target") is not None and m.get("rag") in ("red", "amber")]
        return sorted(off, key=lambda m: m["relative_good"])

    def _headline(self, metrics: List[Dict], data: Dict, ctx: Dict) -> str:
        """The deck's key message: one sentence that the figures on the slides prove."""
        with_target = [m for m in metrics if m.get("target") is not None]
        if with_target:
            off = self._off_target(metrics)
            if not off:
                return f"All {len(with_target)} KPIs with a target are on target."
            named = [f"{m['label']} {m['formatted_value']} (target {m['formatted_target']})" for m in off[:2]]
            if len(off) > 2:
                named.append(f"{len(off) - 2} more")
            lead = " and ".join(named) if len(named) < 3 else f"{named[0]}, {named[1]} and {named[2]}"
            verb = "is" if len(off) == 1 else "are"
            return f"{lead} {verb} off target; {len(with_target) - len(off)} of {len(with_target)} KPIs with a target are on target."

        parts: List[str] = []
        summary = data.get("summary") or {}
        if ctx["dashboard_type"] == "hr" and isinstance(summary.get("retention_rate"), (int, float)):
            parts.append(f"Employee retention is {summary['retention_rate']:.1f}%.")
        elif ctx["dashboard_type"] == "manufacturing" and isinstance(summary.get("overall_oee"), (int, float)):
            parts.append(f"Overall equipment effectiveness is {summary['overall_oee']:.1f}%.")
        alerts = [a for a in data.get("alerts") or [] if isinstance(a, dict) and a.get("severity") in ("critical", "high")]
        if alerts:
            parts.append(f"{len(alerts)} alerts are rated high or critical.")
        if not parts and metrics:
            parts.append("Key figures: " + "; ".join(f"{m['label']} {m['formatted_value']}" for m in metrics[:3]) + ".")
        return " ".join(parts) or f"No figures were returned for {ctx['label']} in {ctx['period']}."

    def _situation_rows(self, metrics: List[Dict], off: List[Dict], data: Dict, ctx: Dict) -> List[Dict[str, str]]:
        with_target = [m for m in metrics if m.get("target") is not None]
        situation = f"{ctx['label']} dashboard, {ctx['period']}: {len(metrics)} measures"
        health = (data.get("business_health_score") or {}).get("overall_score")
        if isinstance(health, (int, float)):
            situation += f"; business health score {health:.0f} of 100 (green from 80, amber from 60)"
        situation += "."
        alerts = [a for a in data.get("alerts") or [] if isinstance(a, dict)]
        if off:
            gaps = "; ".join(f"{m['label']} {m['formatted_value']} against {m['formatted_target']} ({m['formatted_variance']})" for m in off[:3])
            problem = f"{len(off)} of {len(with_target)} KPIs with a target are off target. Largest gaps: {gaps}."
            question = "Which corrective actions should the board approve, and who owns them?"
        elif alerts:
            problem = f"{len(alerts)} alerts are raised; first: {alerts[0].get('message') or alerts[0].get('title') or ''}".rstrip() + "."
            question = "Which of these alerts needs a board decision?"
        else:
            problem = "No KPI is off target and no alert is raised in this data."
            question = "Is any action needed beyond routine monitoring?"
        return [
            {"label": "Situation", "text": situation},
            {"label": "Problem", "text": problem},
            {"label": "Question", "text": question},
        ]

    def _decisions(self, data: Dict, off: List[Dict]) -> List[Dict[str, str]]:
        """Decision rows built only from what the payload holds; missing owners and dates are said to be missing."""
        tba = "To be assigned"
        rows: List[Dict[str, str]] = []
        if off:
            for m in off[:4]:
                rows.append({
                    "what": f"Agree corrective action on {m['label']}",
                    "basis": f"{m['formatted_value']} against target {m['formatted_target']} ({m['formatted_variance']})",
                    "owner": tba, "due": tba,
                })
        else:
            for a in [a for a in data.get("alerts") or [] if isinstance(a, dict)][:4]:
                rows.append({
                    "what": f"Review: {a.get('message') or a.get('title') or ''}",
                    "basis": ", ".join(str(x) for x in (a.get("department") or a.get("domain"), a.get("severity")) if x),
                    "owner": tba, "due": tba,
                })
        for rec in (data.get("recommendations") or [])[:4]:
            if not isinstance(rec, dict):
                continue
            basis = ", ".join(f"{k} {rec[k]}" for k in ("impact", "effort") if rec.get(k))
            rows.append({
                "what": rec.get("title") or rec.get("description") or "",
                "basis": basis,
                "owner": rec.get("owner") or tba,
                "due": str(rec.get("due_date") or tba),
            })
        return rows

    def _format_metric_value(self, value: float, metric_key: str, fmt: str | None = None, currency: str = "") -> str:
        """Format a figure. ``fmt`` is the source KPI's own format (currency/percentage/risk_score/decimal) when it has one."""
        try:
            k = metric_key.lower()
            if fmt is None and any(w in k for w in ("count", "skus", "qty", "customers", "orders", "employees", "headcount", "invoices", "suppliers")):
                return f"{value:,.0f}"
            if fmt == "percentage" or (fmt is None and ('percentage' in k or 'rate' in k or 'growth' in k)):
                return f"{value:.1f}%"
            if fmt == "risk_score" or (fmt is None and 'score' in k):
                return f"{value:.0f}/100"
            if fmt == "currency" or (fmt is None and any(w in k for w in ("amount", "total", "cost", "value", "revenue", "clv", "gst", "spend", "expense", "profit"))):
                return self._money(value, currency)
            return f"{value:,.2f}".rstrip("0").rstrip(".")
        except Exception:
            return str(value)

    # ------------------------------------------------------------------
    # Evidence slides (each returns None when the payload cannot support it)
    # ------------------------------------------------------------------

    def _revenue_slide(self, data: Dict, ctx: Dict) -> Dict[str, Any] | None:
        trends = data.get("trends") or {}
        values, months = trends.get("revenue"), trends.get("revenue_months")
        if not (isinstance(values, list) and isinstance(months, list) and len(values) == len(months) >= 2):
            return None
        nums = [v for v in values if isinstance(v, (int, float))]
        if len(nums) < 2:
            return None
        div, prefix = self._scale(max(abs(v) for v in nums))
        unit = f"{prefix}{ctx['currency']}"
        last, prev = values[-1], values[-2]
        peak_i = max(range(len(values)), key=lambda i: values[i] if isinstance(values[i], (int, float)) else float("-inf"))
        message = f"Revenue was {self._money(last, ctx['currency'])} in {months[-1]}"
        if isinstance(last, (int, float)) and isinstance(prev, (int, float)) and prev:
            message += f", {self._signed((last - prev) / abs(prev) * 100)} on {months[-2]}"
        message += f"; the {len(values)}-month peak was {self._money(values[peak_i], ctx['currency'])} in {months[peak_i]}."
        return self._slide("chart", "Results", message, {
            "title": f"Revenue by month, {unit}",
            "chart_type": "bar",
            "chart_data": {
                "labels": months,
                "datasets": [{"label": f"Revenue, {unit}", "scenario": "AC",
                              "data": [round(v / div, 1) if isinstance(v, (int, float)) else None for v in values]}],
            },
            "annotate": ["peak", "latest"],
            "footnote": "Revenue excludes tax and is net of credit notes; the window is always the trailing 12 months.",
        }, measure=f"Revenue in {unit}", period=f"{months[0]}..{months[-1]}")

    def _department_slide(self, data: Dict, ctx: Dict) -> Dict[str, Any] | None:
        scores = (data.get("business_health_score") or {}).get("department_scores")
        if not isinstance(scores, dict) or len(scores) < 2:
            return None
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        name = lambda d: _DOMAIN_LABELS.get(d, d.capitalize())
        low = ranked[-1]
        below = sum(1 for _d, s in ranked if s < 80)
        message = f"{name(low[0])} scores lowest at {low[1]:.0f} of 100; {below} of {len(ranked)} departments score below 80."
        return self._slide("chart", "Results", message, {
            "title": "Health score by department, 0 to 100",
            "chart_type": "bar",
            "chart_data": {
                "labels": [name(d) for d, _s in ranked],
                "datasets": [{"label": "Health score", "scenario": "AC", "data": [s for _d, s in ranked]}],
            },
            "reference": [{"value": 80, "label": "Green from 80"}],
            "footnote": "Department score is the mean of its KPIs scored green 100, amber 70, red 30; the overall score weights departments.",
        }, measure="Health score, 0 to 100")

    def _variance_trend_slide(self, data: Dict, ctx: Dict) -> Dict[str, Any] | None:
        items = (data.get("variance_trends") or {}).get("monthly_variances")
        points = [(i.get("month", ""), i.get("variance_percentage")) for i in items or [] if isinstance(i, dict)]
        nums = [(m, v) for m, v in points if isinstance(v, (int, float))]
        if not nums:
            return None
        lo, hi = min(nums, key=lambda p: p[1]), max(nums, key=lambda p: p[1])
        message = f"Variance to plan ended at {self._signed(nums[-1][1])} in {nums[-1][0]}; it ranged from {self._signed(lo[1])} to {self._signed(hi[1])} over {len(nums)} months."
        return self._slide("chart", "Results", message, {
            "title": "Variance to plan by month, %",
            "chart_type": "bar",
            "chart_data": {
                "labels": [m for m, _v in points],
                "datasets": [{"label": "Variance to plan, %", "variance": "neutral",
                              "data": [v if isinstance(v, (int, float)) else None for _m, v in points]}],
            },
            "reference": [{"value": 0, "label": "Plan"}],
        }, measure="Variance to plan in %")

    def _plan_actual_slide(self, data: Dict, ctx: Dict) -> Dict[str, Any] | None:
        items = (data.get("variance_trends") or {}).get("monthly_variances")
        rows = [i for i in items or [] if isinstance(i, dict) and isinstance(i.get("budget"), (int, float)) and isinstance(i.get("actual"), (int, float))]
        if not rows:
            return None
        div, prefix = self._scale(max(max(abs(r["budget"]), abs(r["actual"])) for r in rows))
        unit = f"{prefix}{ctx['currency']}"
        plan, actual = sum(r["budget"] for r in rows), sum(r["actual"] for r in rows)
        message = f"Actual was {self._money(actual, ctx['currency'])} against plan {self._money(plan, ctx['currency'])} over {len(rows)} months"
        if plan:
            message += f" ({self._signed((actual - plan) / abs(plan) * 100)})"
        return self._slide("chart", "Results", message + ".", {
            "title": f"Plan and actual by month, {unit}",
            "chart_type": "bar",
            "chart_data": {
                "labels": [r.get("month", "") for r in rows],
                "datasets": [
                    {"label": "Plan", "scenario": "PL", "data": [round(r["budget"] / div, 1) for r in rows]},
                    {"label": "Actual", "scenario": "AC", "data": [round(r["actual"] / div, 1) for r in rows]},
                ],
            },
        }, measure=f"Plan and actual in {unit}")

    def _departmental_slide(self, data: Dict, ctx: Dict) -> Dict[str, Any] | None:
        depts = [d for d in data.get("departmental_analysis") or [] if isinstance(d, dict)]
        if not depts:
            return None
        shown = depts[:8]
        money = lambda v: self._money(v, ctx["currency"]) if isinstance(v, (int, float)) else "-"
        pct = lambda v: self._signed(v) if isinstance(v, (int, float)) else "-"
        rows = [[d.get("department", ""), money(d.get("budget")), money(d.get("actual")),
                 pct(d.get("variance_percentage")), str(d.get("status", "")).title()] for d in shown]
        with_var = [d for d in shown if isinstance(d.get("variance_percentage"), (int, float))]
        message = f"{len(shown)} departments shown."
        if with_var:
            top = max(with_var, key=lambda d: abs(d["variance_percentage"]))
            message = f"{top.get('department', '')} has the largest variance to plan, {self._signed(top['variance_percentage'])}, of {len(shown)} departments."
        return self._slide("table", "Results", message, {
            "title": f"Plan, actual and variance by department, {ctx['currency']}",
            "table_data": {"headers": ["Department", "Plan", "Actual", "Variance", "Status"], "rows": rows,
                           "align": ["left", "right", "right", "right", "left"]},
            "layout": "performance_table",
        }, measure=f"Plan and actual in {ctx['currency']}")

    def _target_slide(self, metrics: List[Dict], ctx: Dict) -> Dict[str, Any] | None:
        """Deviation of every targeted KPI from its target, positive meaning better than target."""
        with_target = sorted((m for m in metrics if m.get("target") is not None), key=lambda m: m["relative_good"])
        if not with_target:
            return None
        worst = with_target[0]
        off = len(self._off_target(metrics))
        message = f"{off} of {len(with_target)} KPIs are off target; {worst['label']} is furthest, {abs(worst['relative_good']):.1f}% on the unfavourable side ({worst['formatted_value']} against {worst['formatted_target']})." if worst["relative_good"] < 0 else f"All {len(with_target)} KPIs with a target are on or better than target."
        return self._slide("chart", "Results", message, {
            "title": "Deviation from target by KPI, % of target",
            "chart_type": "bar",
            "chart_data": {
                "labels": [m["label"] for m in with_target],
                "datasets": [{"label": "Deviation from target, %", "variance": "up-good",
                              "data": [m["relative_good"] for m in with_target]}],
            },
            "reference": [{"value": 0, "label": "Target"}],
            "footnote": "Positive is better than target, whichever way the KPI is measured.",
        }, measure="Deviation from target in %")

    # ------------------------------------------------------------------
    # Export helpers
    # ------------------------------------------------------------------
    
    def _get_export_options(self) -> Dict[str, Any]:
        """Get available export options"""
        return {
            "formats": ["pdf", "powerpoint", "json", "html"],
            "layouts": ["executive", "detailed", "handout"],
            "customization": {
                "include_charts": True,
                "include_tables": True,
                "include_recommendations": True,
                "company_branding": True
            }
        }
    
    def _get_presentation_settings(self) -> Dict[str, Any]:
        """Get presentation mode settings"""
        return {
            "fullscreen_mode": True,
            "auto_advance": False,
            "transition_effects": True,
            "presenter_notes": True,
            "slide_duration": 30,  # seconds
            "navigation_controls": True,
            "theme_customization": True
        }
    
    def generate_powerpoint_export(self, presentation_data: Dict) -> Dict[str, Any]:
        """Generate PowerPoint export data.

        Returns structured slide data, NOT a .pptx binary — no python-pptx
        generation is implemented. download_ready/message were previously
        worded as if a file were ready to download, which is misleading.
        See plan-eng-review D3.10.
        """
        try:
            export_data = {
                "format": "powerpoint",
                "slides": presentation_data.get('slides', []),
                "metadata": presentation_data.get('metadata', {}),
                "export_instructions": {
                    "slide_size": "16:9",
                    "font_family": "Arial",
                    "base_font_size": 24,
                    "template": "professional"
                },
                "generated_at": frappe.utils.now(),
                "download_ready": False
            }

            return {
                "status": "success",
                "data": export_data,
                "message": _("Structured slide data prepared (not a downloadable .pptx file)")
            }

        except Exception as e:
            logger.error(f"Error generating PowerPoint export: {e}")
            return {
                "status": "error", 
                "message": str(e)
            }
    
    def generate_pdf_export(self, presentation_data: Dict) -> Dict[str, Any]:
        """Generate PDF export data.

        Returns structured page data, NOT a .pdf binary — no PDF-rendering
        library (e.g. reportlab/weasyprint) generation is implemented. Same
        honesty fix as ``generate_powerpoint_export``. See plan-eng-review
        D3.10.
        """
        try:
            export_data = {
                "format": "pdf",
                "pages": self._convert_slides_to_pages(presentation_data.get('slides', [])),
                "metadata": presentation_data.get('metadata', {}),
                "formatting": {
                    "page_size": "A4",
                    "orientation": "landscape",
                    "margins": "standard",
                    "header_footer": True
                },
                "generated_at": frappe.utils.now(),
                "download_ready": False
            }
            
            return {
                "status": "success",
                "data": export_data,
                "message": _("Structured page data prepared (not a downloadable .pdf file)")
            }
            
        except Exception as e:
            logger.error(f"Error generating PDF export: {e}")
            return {
                "status": "error",
                "message": str(e)
            }
    
    def _convert_slides_to_pages(self, slides: List) -> List[Dict[str, Any]]:
        """Convert slide format to PDF page format"""
        pages = []
        
        for slide in slides:
            page = {
                "page_number": slide.get('id', 1),
                "content": slide.get('content', {}),
                "layout": slide.get('layout', {}),
                "colors": slide.get('colors', {}),
                "type": slide.get('type', 'standard')
            }
            pages.append(page)
        
        return pages