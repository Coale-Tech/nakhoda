"""
HR Intelligence Module.

Pure-Ibis rewrite of the HR surface. Every aggregate compiles to one SQL
statement and runs inside MariaDB; the Python process only materialises
the final, already-aggregated result (a handful of rows in the worst case).

Source doctypes (HRMS app):
    Employee           - headcount, attrition, dept composition
    Salary Slip        - payroll aggregates (may be empty on sites without
                         a payroll cycle; every payroll function is written
                         so the empty result is a valid zero, not an
                         exception)
    Attendance         - present/absent/late aggregates
    Leave Application  - leave volume

Sites without HRMS installed (no Employee table) raise a clean error from
the API layer, not a stack trace -- HR is opt-in for ERPNext deployments
that don't run payroll in-house.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any, Dict, List

if TYPE_CHECKING:
    pass  # no pandas / numpy / sklearn in this rewrite

import frappe
from frappe import _
from frappe.utils import add_days, add_months, add_years, get_last_day, getdate

from nakhoda.intelligence.ibis_source import (
    base_currency as _base_currency,
    default_company,
    scalar as _scalar,
    t,
)

def _now_iso() -> str:
    return datetime.now().isoformat()

# Below this many active employees a single person moves a rate by several points,
# so attrition and attendance are indicative only.
MIN_RELIABLE_HEADCOUNT = 30
# A department with fewer staff than this shows no pay figure: with one or two people the average is a person's salary.
MIN_DEPARTMENT_STAFF = 3
# The headcount chart keeps the latest 25 points (two years of month ends plus the opening).
MAX_TREND_POINTS = 25


def _as_date(value) -> date | None:
    """A date from whatever the driver returned: date, datetime, Timestamp, NaT or None."""
    return None if value is None or value != value else getdate(value)



def _period_start_date(period: str, company: str | None = None) -> date:
    """Resolve a period keyword, or the start of an encoded custom range
    (see `nakhoda.intelligence.utils.parse_custom_range`), to a ``date``. ``YTD``
    resolves to the company's fiscal year start (e.g. April 1 for an
    Apr-Mar fiscal year, via `financial_intelligence._fiscal_year_for`) --
    not the calendar year. Every other "YTD" consumer in this codebase
    (Financial/Tax/Strategic Finance) already means fiscal year; this one
    silently meant calendar year until fixed, which is why HR's own YTD
    figures and every Executive KPI routed through `_resolve_date_filter`
    understated the window whenever the fiscal year starts before Jan 1
    of the current calendar year (e.g. an Apr-Mar fiscal year in Q1)."""
    from nakhoda.intelligence.utils import parse_custom_range

    custom = parse_custom_range(period)
    if custom:
        return custom[0].date()
    today = date.today()
    if period == "MTD":
        return today.replace(day=1)
    if period == "QTD":
        quarter_start = ((today.month - 1) // 3) * 3 + 1
        return today.replace(month=quarter_start, day=1)
    if period == "YTD":
        from nakhoda.intelligence.ibis_source import default_company
        from nakhoda.intelligence.financial_intelligence import _fiscal_year_for

        fy = _fiscal_year_for(company or default_company() or "")
        return datetime.strptime(fy["start_date"], "%Y-%m-%d").date()
    # TTM
    # `add_months` returns a string for a string input; every caller treats this as a date.
    return getdate(add_months(today, -12))


def _period_end_date(period: str) -> date:
    """End date paired with `_period_start_date`: today, unless `period` is
    an encoded custom range, in which case its own end. Every HR query
    genuinely enforces this as an upper bound (``.between(from_date,
    to_date)``), unlike Marketing's, which are start-bounded only -- see
    the comment on `marketing_intelligence._period_start_date`."""
    from nakhoda.intelligence.utils import parse_custom_range

    custom = parse_custom_range(period)
    return custom[1].date() if custom else date.today()


# One attrition threshold set, used by the headcount verdict, the attrition
# tile, the risk score and the recommendations (was 12/15/20 in four places).
ATTRITION_HIGH_PCT = 15
ATTRITION_CRITICAL_PCT = 20
# A quarter, in days. Projections scale the period's own rate to this.
QUARTER_DAYS = 91.25


def _no_payroll(note: str) -> Dict[str, Any]:
    """Payroll with no Salary Slips: every figure is unmeasured (None), never a 0 that reads as a real cost."""
    return {
        "total_payroll_cost": None,
        "average_salary": None,
        "cost_per_employee": None,
        "employees_on_payroll": None,
        "deduction_rate_pct": None,
        "payroll_efficiency": "no_data",
        "payroll_data_note": note,
    }


def _median(values: List[float]) -> float:
    """Plain-Python median. Operates on a list of at most a few hundred
    per-department averages, so no numpy needed."""
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    if n % 2 == 0:
        return (s[n // 2 - 1] + s[n // 2]) / 2
    return s[n // 2]


def _variance(values: List[float]) -> float:
    """Plain-Python variance (population)."""
    if not values:
        return 0.0
    m = sum(values) / len(values)
    return sum((v - m) ** 2 for v in values) / len(values)


def _shannon_normalised(counts: List[int]) -> float:
    """Shannon diversity index normalised to 0-100, matching the
    pre-existing formula the frontend expects."""
    total = sum(counts)
    if not counts or total == 0 or len(counts) < 2:
        return 0
    import math

    proportions = [c / total for c in counts if c > 0]
    diversity = -sum(p * math.log2(p) for p in proportions)
    max_div = math.log2(len(counts))
    return round((diversity / max_div * 100), 1) if max_div > 0 else 0


def _text_or_none(value) -> str | None:
    """A text cell from whatever the driver returned: None, NaN and "" are all "not set"."""
    return None if value is None or value != value or value == "" else str(value)


def workforce_gaps(positions: List[Dict[str, Any]], staff: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Gap per approved position: approved minus filled, summed over duplicate rows.

    ``positions`` are ``{department, designation, positions}``, one per Staffing Plan Detail row
    (department is None when the plan names none, which speaks for the whole company).
    ``staff`` are active-employee counts ``{department, designation, count}``. Two rows with the
    same department and designation are one position pool: their approved numbers add, and the
    people filled are counted once. The gap is signed (negative is over-filled).
    """
    approved: Dict[tuple, int] = {}
    for p in positions:
        key = (p["department"], p["designation"])
        approved[key] = approved.get(key, 0) + int(p["positions"])

    def filled(department, designation) -> int:
        return sum(
            int(s["count"]) for s in staff
            if s["designation"] == designation and (department is None or s["department"] == department)
        )

    rows = []
    for (department, designation), n in approved.items():
        f = filled(department, designation)
        rows.append({
            "department": department, "designation": designation,
            "approved": n, "filled": f, "gap": n - f, "over_by": max(f - n, 0),
        })
    rows.sort(key=lambda r: (-r["gap"], r["designation"], r["department"] or ""))
    return {
        "rows": rows,
        "approved_positions": sum(r["approved"] for r in rows),
        "filled_positions": sum(r["filled"] for r in rows),
        "open_positions": sum(max(r["gap"], 0) for r in rows),
        "over_filled": sum(r["over_by"] for r in rows),
    }


class HRIntelligence:
    """Pure-Ibis HR analytics. No training, no caching, no background job."""

    def __init__(self, period: str = "YTD"):
        self.model_name = "HRIntelligence"
        self.period = period
        self.company = default_company()
        self.from_date = _period_start_date(period, self.company)
        self.to_date = _period_end_date(period)
        self.base_currency = _base_currency(self.company)

    def train(self) -> Dict[str, Any]:
        """Generate the full HR overview payload. The Vue dashboard reads
        every top-level key below, so the shape must match exactly."""
        return {
            "status": "success",
            "period": self.period,
            "period_start": self.from_date.isoformat(),
            "period_end": self.to_date.isoformat(),
            "generated_at": _now_iso(),
            "company": self.company,
            "base_currency": self.base_currency,
            "headcount_metrics": self._analyze_headcount(),
            "attrition_metrics": self._analyze_attrition(),
            "payroll_metrics": self._analyze_payroll(),
            "payroll_metrics_prior": self._payroll_prior_year(),
            "attendance_metrics": self._analyze_attendance(),
            "leave_metrics": self._analyze_leave(),
            "workforce_composition": self._analyze_workforce_composition(),
            "department_health": self._analyze_department_health(),
            "compensation_analysis": self._analyze_compensation(),
            "engagement_indicators": self._analyze_engagement(),
            "attrition_risk": self._predict_attrition_risk(),
            "hiring_forecast": self._forecast_hiring_needs(),
            "workforce_plan": self._workforce_plan(),
            "recommendations": self._generate_hr_recommendations(),
        }

    def predict(self) -> Dict[str, Any]:
        """Backward-compat alias for callers that expect a sklearn-style
        ``predict()``. The endpoint has no real "model" to predict with --
        every call computes fresh, so this is the same dict as ``train``."""
        return self.train()

    def get_hr_overview(self, period: str = "YTD") -> Dict[str, Any]:
        """Instance-method form of the module-level ``get_hr_overview``
        wrapper. Used by ``HRIntelligenceAgent`` (``agents/hr_agent.py``)
        and ``ExecutiveIntelligence`` (``ml/executive_intelligence.py``),
        which instantiate ``HRIntelligence()`` and call this on the
        instance. Re-instantiates with the requested ``period`` so a
        caller holding an instance built with one window can ask for
        another without rebuilding the object themselves."""
        if period == self.period:
            return self.train()
        return HRIntelligence(period=period).train()

    def _compressed_corpora(self) -> Dict[str, Any]:
        """Pre-aggregate everything once and reuse across the slices.

        Saves a handful of round-trips when the dashboard hits six tabs
        of analytics in one render. Returns plain dicts of scalars /
        per-row aggregates that downstream methods consume.
        """
        if hasattr(self, '_corpora_cache'):
            return self._corpora_cache  # type: ignore[attr-defined]

        employee = t("Employee")
        emp_active = employee.filter(employee["status"] == "Active")

        total_active = _scalar(emp_active.aggregate(n=emp_active.count()))

        # Period hires (every status but Inactive, with date_of_joining in the window).
        # Inactive employees are on no headcount (`_headcount_bounds`), so counting them
        # here as well broke opening + hires - exits = closing.
        # Use a bound intermediate so the count belongs to the filtered
        # relation; referencing the original `employee` after `.filter()`
        # triggers the documented "belong to another relation" IntegrityError.
        emp_hires = employee.filter(
            (employee["status"] != "Inactive")
            & employee["date_of_joining"].between(
                str(self.from_date), str(self.to_date)
            )
        )
        new_hires = _scalar(emp_hires.aggregate(n=emp_hires.count()))

        # Period exits (every status but Inactive, with relieving_date in the window).
        # Same gotcha as above: bind the filtered table to a local so the
        # count and sum belong to that relation.
        emp_exits = employee.filter(
            (employee["status"] != "Inactive")
            & employee["relieving_date"].between(
                str(self.from_date), str(self.to_date)
            )
        )
        exits_df = (
            emp_exits
            .aggregate(
                total=emp_exits.count(),
                voluntary=(
                    emp_exits["resignation_letter_date"].notnull().cast("int").sum()
                ),
                # Involuntary only when a non-resignation reason is recorded;
                # exits with neither field set are unclassified, not involuntary.
                involuntary=(
                    (emp_exits["resignation_letter_date"].isnull()
                     & emp_exits["reason_for_leaving"].notnull()
                     & (emp_exits["reason_for_leaving"] != "")).cast("int").sum()
                ),
            )
            .execute()
        )
        total_exits = 0
        voluntary_exits = 0
        involuntary_exits = 0
        if exits_df is not None and len(exits_df):
            total_exits = int(exits_df.iloc[0].get("total") or 0)
            voluntary_exits = int(exits_df.iloc[0].get("voluntary") or 0)
            involuntary_exits = int(exits_df.iloc[0].get("involuntary") or 0)

        # The window of equal length just before the period, for the overview's
        # "vs prior period" chips. Same filters as the period counts above.
        prior_from, prior_to = self._prior_window()
        prior_hires = employee.filter(
            (employee["status"] != "Inactive")
            & employee["date_of_joining"].between(str(prior_from), str(prior_to))
        )
        prior_exits = employee.filter(
            (employee["status"] != "Inactive")
            & employee["relieving_date"].between(str(prior_from), str(prior_to))
        )
        prior_new_hires = _scalar(prior_hires.aggregate(n=prior_hires.count()))
        prior_total_exits = _scalar(prior_exits.aggregate(n=prior_exits.count()))

        # Department composition (active only).
        # Ibis gotcha: count must reference the filtered+grouped relation,
        # not the original `employee` table, or you get the
        # "belong to another relation" IntegrityError. Bind to a local.
        #
        # Include unassigned (NULL/empty department) as an explicit
        # "(Unassigned)" bucket so the breakdown reconciles with the
        # active headcount. Previously these were silently dropped: the
        # dashboard's `department_count` and per-department totals summed
        # to fewer than `total_employees`, leaving the breakdown card
        # unable to explain where 3 of every 10 active employees went.
        emp_active_dept = emp_active.mutate(
            _dept=(
                ibis.cases(
                    (employee["department"].isnull(), "(Unassigned)"),
                    (employee["department"] == "", "(Unassigned)"),
                    else_=employee["department"],
                )
            )
        )
        dept_df = (
            emp_active_dept
            .group_by(emp_active_dept["_dept"].name("department"))
            .aggregate(count=emp_active_dept.count())
            .order_by([ibis.desc("count"), "department"])
            .execute()
        )
        dept_breakdown = []
        if dept_df is not None and len(dept_df):
            for _, r in dept_df.iterrows():
                dept_breakdown.append({
                    "department": r.get("department"),
                    "count": int(r.get("count") or 0),
                })

        # Employment type composition (active only).
        # Same NULL/empty handling: bucket as "(Unassigned)" so the
        # breakdown reconciles with the active headcount.
        emp_active_emptype = emp_active.mutate(
            _etype=(
                ibis.cases(
                    (employee["employment_type"].isnull(), "(Unassigned)"),
                    (employee["employment_type"] == "", "(Unassigned)"),
                    else_=employee["employment_type"],
                )
            )
        )
        emptype_df = (
            emp_active_emptype
            .group_by(emp_active_emptype["_etype"].name("employment_type"))
            .aggregate(count=emp_active_emptype.count())
            .execute()
        )
        emp_type_breakdown = []
        if emptype_df is not None and len(emptype_df):
            for _, r in emptype_df.iterrows():
                emp_type_breakdown.append({
                    "employment_type": r.get("employment_type"),
                    "count": int(r.get("count") or 0),
                })

        # Gender composition (active only).
        # Same NULL/empty handling: bucket as "(Unspecified)" so the
        # breakdown reconciles with the active headcount.
        emp_active_gender = emp_active.mutate(
            _gender=(
                ibis.cases(
                    (employee["gender"].isnull(), "(Unspecified)"),
                    (employee["gender"] == "", "(Unspecified)"),
                    else_=employee["gender"],
                )
            )
        )
        gender_df = (
            emp_active_gender
            .group_by(emp_active_gender["_gender"].name("gender"))
            .aggregate(count=emp_active_gender.count())
            .execute()
        )
        gender_dist = []
        if gender_df is not None and len(gender_df):
            for _, r in gender_df.iterrows():
                gender_dist.append({
                    "gender": r.get("gender"),
                    "count": int(r.get("count") or 0),
                })

        self._corpora_cache = {
            "total_active": int(total_active),
            "new_hires": int(new_hires),
            "prior_new_hires": int(prior_new_hires),
            "prior_exits": int(prior_total_exits),
            "total_exits": total_exits,
            "voluntary_exits": voluntary_exits,
            "involuntary_exits": involuntary_exits,
            "department_breakdown": dept_breakdown,
            "employment_type_breakdown": emp_type_breakdown,
            "gender_dist": gender_dist,
        }
        return self._corpora_cache

    def _headcount_bounds(self) -> tuple[int, int]:
        """Employees on the books the day before the period starts and on its last day.

        Counted from joining/relieving dates. Reversing the net change from
        today's headcount is wrong: hires who already left or went inactive
        are in `new_hires` but not in today's headcount, so the start came out
        too low. Inactive employees have no leaving date, so they are in
        neither count.
        """

        def on(day) -> int:
            e = t("Employee")
            f = e.filter(
                (e["status"] != "Inactive")
                & (e["date_of_joining"] <= str(day))
                & (e["relieving_date"].isnull() | (e["relieving_date"] > str(day)))
            )
            return int(_scalar(f.aggregate(n=f.count())))

        return on(getdate(self.from_date) - timedelta(days=1)), on(self.to_date)

    def _prior_window(self) -> tuple[date, date]:
        """The window of equal length immediately before the period."""
        start, end = getdate(self.from_date), getdate(self.to_date)
        prior_end = start - timedelta(days=1)
        return prior_end - (end - start), prior_end

    def _headcount_trend(self) -> List[Dict[str, Any]]:
        """Headcount the day before the period, at every month end inside it and on its last day.

        Same rule as `_headcount_bounds` (on the books = not Inactive, joined, not yet
        relieved), counted from one query of joining and relieving dates.
        """
        return self._headcount_trends()[0]

    def _headcount_trend_prior(self) -> List[Dict[str, Any]]:
        """The same points one year earlier (PY): each date shifted back a year, a month end
        staying a month end. `aligned_to` is the current-period point it pairs with."""
        return self._headcount_trends()[1]

    def _headcount_trends(self) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        cached = getattr(self, "_trends_cache", None)
        if cached is not None:
            return cached
        e = t("Employee")
        on_books = e.filter(e["status"] != "Inactive")
        df = on_books.select(
            on_books["date_of_joining"].name("joined"), on_books["relieving_date"].name("left")
        ).execute()
        spans = []
        if df is not None and len(df):
            for joined, left in zip(df["joined"], df["left"]):
                joined = _as_date(joined)
                if joined:
                    spans.append((joined, _as_date(left)))

        start, end = getdate(self.from_date) - timedelta(days=1), getdate(self.to_date)
        days = [start]
        month_end = get_last_day(start)
        while month_end < end:
            if month_end > start:
                days.append(month_end)
            month_end = get_last_day(add_days(month_end, 1))
        days.append(end)
        days = days[-MAX_TREND_POINTS:]

        def label(d: date) -> str:
            return d.strftime("%b %y") if d == get_last_day(d) else f"{d.day} {d.strftime('%b %y')}"

        def on_books_at(d: date) -> int:
            return sum(1 for joined, left in spans if joined <= d and (left is None or left > d))

        def year_before(d: date) -> date:
            p = getdate(add_years(d, -1))
            return get_last_day(p) if d == get_last_day(d) else p

        current = [{"date": str(d), "label": label(d), "headcount": on_books_at(d)} for d in days]
        prior = [
            {"date": str(year_before(d)), "aligned_to": str(d), "headcount": on_books_at(year_before(d))}
            for d in days
        ]
        self._trends_cache = (current, prior)
        return self._trends_cache

    def _analyze_headcount(self) -> Dict[str, Any]:
        c = self._compressed_corpora()
        total_active = c["total_active"]
        new_hires = c["new_hires"]
        exits = c["total_exits"]
        # Net growth is closing minus opening headcount, the same two counts the
        # headcount chart plots. `new_hires - exits` counted hires who have since
        # left the books, so it disagreed with the chart ("+1 net" beside "unchanged").
        opening, closing = self._headcount_bounds()
        net_change = closing - opening

        growth_rate = (net_change / opening * 100) if opening else 0
        # One exit rate everywhere: `attrition_metrics.attrition_rate_pct` (exits over average headcount).
        # A second "turnover" rate over active headcount used to ride along here and disagreed with it.
        attrition_rate = self._analyze_attrition()["attrition_rate_pct"]
        hire_rate = (new_hires / total_active * 100) if total_active else 0

        dept = c["department_breakdown"]
        largest_dept = dept[0] if dept else {}
        smallest_dept = dept[-1] if dept else {}

        return {
            "total_employees": total_active,
            "new_hires": new_hires,
            "exits": exits,
            "net_growth": net_change,
            "growth_rate_pct": round(growth_rate, 2),
            "hire_rate_pct": round(hire_rate, 2),
            "opening_headcount": opening,
            "closing_headcount": closing,
            "headcount_trend": self._headcount_trend(),
            "headcount_trend_prior": self._headcount_trend_prior(),
            "prior_new_hires": c["prior_new_hires"],
            "prior_exits": c["prior_exits"],
            "small_sample": total_active < MIN_RELIABLE_HEADCOUNT,
            "headcount_basis": "Closing minus opening headcount, counted from joining and relieving dates",
            # opening + hires - exits = closing, one population (Inactive employees excluded everywhere).
            "headcount_flow_basis": f"{opening} at start + {new_hires} hires - {exits} exits = {closing} at end",
            "headcount_flow_gap": closing - (opening + new_hires - exits),
            "largest_department": largest_dept.get("department") or "N/A",
            "smallest_department": smallest_dept.get("department") or "N/A",
            "department_count": len(dept),
            "headcount_health": "healthy" if growth_rate >= 0 and attrition_rate < ATTRITION_HIGH_PCT else "needs_attention",
        }

    def _analyze_attrition(self) -> Dict[str, Any]:
        c = self._compressed_corpora()
        total_exits = c["total_exits"]
        voluntary_exits = c["voluntary_exits"]
        involuntary_exits = c["involuntary_exits"]

        # Industry-standard formula: exits / average headcount over the
        # period, where average headcount = (start + end) / 2.
        start_headcount, end_headcount = self._headcount_bounds()
        avg_headcount = (start_headcount + end_headcount) / 2
        attrition_rate = (total_exits / avg_headcount * 100) if avg_headcount > 0 else 0

        voluntary_rate = (voluntary_exits / total_exits * 100) if total_exits else 0
        involuntary_rate = (involuntary_exits / total_exits * 100) if total_exits else 0

        attrition_risk = "low"
        if attrition_rate > ATTRITION_CRITICAL_PCT:
            attrition_risk = "high"
        elif attrition_rate > ATTRITION_HIGH_PCT:
            attrition_risk = "medium"

        period_label = (
            f"{self.from_date} to {self.to_date}" if self.period.startswith("custom:") else self.period
        )

        return {
            "period_label": period_label,
            "label": _("Attrition rate ({0})").format(period_label),
            "attrition_rate_pct": round(attrition_rate, 2),
            "total_exits": total_exits,
            "voluntary_exits": voluntary_exits,
            "involuntary_exits": involuntary_exits,
            # Exits with no recorded reason, so voluntary + involuntary + unspecified = total_exits.
            "unspecified_exits": max(total_exits - voluntary_exits - involuntary_exits, 0),
            "voluntary_rate_pct": round(voluntary_rate, 2),
            "involuntary_rate_pct": round(involuntary_rate, 2),
            "attrition_risk_level": attrition_risk,
            "benchmark_comparison": "above_average" if attrition_rate > ATTRITION_HIGH_PCT else "below_average",
        }

    def _analyze_payroll(self) -> Dict[str, Any]:
        """Payroll aggregates over Salary Slip. Returns zeroed-out structure
        on sites with no payroll cycle (Salary Slip table empty)."""
        if hasattr(self, '_payroll_cache'):
            return self._payroll_cache  # type: ignore[attr-defined]

        if not frappe.db.table_exists("Salary Slip"):
            return _no_payroll("Salary Slip table not available on this site")

        ss = t("Salary Slip")
        ss_period = ss.filter(
            (ss["docstatus"] == 1)
            & (ss["start_date"] <= str(self.to_date))
            & (ss["end_date"] >= str(self.from_date))
        )

        # Single aggregate for the totals row. References must point at
        # `ss_period`, the filtered table, not the original `ss`.
        totals_df = (
            ss_period.aggregate(
                total_gross=ss_period["gross_pay"].sum(),
                total_deductions=ss_period["total_deduction"].sum(),
                total_net=ss_period["net_pay"].sum(),
                avg_gross=ss_period["gross_pay"].mean(),
                employees_paid=ss_period["employee"].nunique(),
            ).execute()
        )

        if totals_df is None or not len(totals_df):
            return _no_payroll("No Salary Slip records in this period")

        r = totals_df.iloc[0]
        total_gross = float(r.get("total_gross") or 0)

        total_net = float(r.get("total_net") or 0)
        avg_gross = float(r.get("avg_gross") or 0)
        employees_paid = int(r.get("employees_paid") or 0)

        # A non-grouped aggregate always returns exactly one row from SQL
        # (SUM/AVG NULL, COUNT(DISTINCT) 0) even when `ss_period` matched
        # zero Salary Slips -- so `len(totals_df)` above is always 1 and
        # never catches this case. Check the actual row count via
        # `employees_paid` instead; without this, a site with no payroll
        # data for the period silently falls through to the "success"
        # return below with every figure coerced to 0 by `or 0`, reporting
        # `payroll_efficiency: "optimal"` for a company with no payroll
        # cycle at all instead of the honest no_data branch.
        if employees_paid == 0:
            return _no_payroll("No Salary Slip records in this period")

        # Department breakdown via Employee join
        dept_payroll_df = (
            ss_period
            .join(t("Employee"), ss_period["employee"] == t("Employee")["name"])
            .filter(t("Employee")["department"].notnull() & (t("Employee")["department"] != ""))
            .group_by(t("Employee")["department"].name("department"))
            .aggregate(
                total_cost=ss_period["gross_pay"].sum(),
                avg_cost=ss_period["gross_pay"].mean(),
                employee_count=ss_period["employee"].nunique(),
            )
            .order_by([ibis.desc("total_cost"), "department"])
            .execute()
        )
        dept_payroll = []
        if dept_payroll_df is not None and len(dept_payroll_df):
            for _, row in dept_payroll_df.iterrows():
                dept_payroll.append({
                    "department": row.get("department"),
                    "total_cost": float(row.get("total_cost") or 0),
                    "avg_cost": float(row.get("avg_cost") or 0),
                    "employee_count": int(row.get("employee_count") or 0),
                })

        cost_per_employee = total_gross / employees_paid if employees_paid else 0
        deduction_rate = (
            (total_gross - total_net) / total_gross * 100
            if total_gross
            else 0
        )

        self._payroll_cache = {
            "total_payroll_cost": total_gross,
            "average_salary": avg_gross,
            "cost_per_employee": cost_per_employee,
            "employees_on_payroll": employees_paid,
            "deduction_rate_pct": round(deduction_rate, 2),
            "payroll_efficiency": "optimal" if deduction_rate < 25 else "review_needed",
            "department_breakdown": dept_payroll,
        }
        return self._payroll_cache

    def _payroll_prior_year(self) -> Dict[str, Any]:
        """Payroll of the same window one year earlier (PY), by the same rules as the period."""
        prior = type(self)(period=self.period)
        prior.from_date = getdate(add_years(self.from_date, -1))
        prior.to_date = getdate(add_years(self.to_date, -1))
        return {
            **prior._analyze_payroll(),
            "period_start": prior.from_date.isoformat(),
            "period_end": prior.to_date.isoformat(),
        }

    def _analyze_attendance(self) -> Dict[str, Any]:
        if hasattr(self, '_attendance_cache'):
            return self._attendance_cache  # type: ignore[attr-defined]

        if not frappe.db.table_exists("Attendance"):
            return {
                "attendance_rate_pct": 0,
                "late_arrivals": 0,
                "total_attendance_records": 0,
                "attendance_health": "no_data",
                "productivity_indicator": "unknown",
                "attendance_data_note": "Attendance table not available on this site",
            }

        att = t("Attendance")
        period_att = att.filter(
            (att["docstatus"] == 1)
            & att["attendance_date"].between(str(self.from_date), str(self.to_date))
        )

        # Ibis gotcha: aggregate metrics must reference the filtered
        # relation (`period_att`), not the original `att` table, or you
        # get the "belong to another relation" IntegrityError.
        #
        # Attendance rate previously counted ONLY `status == "Present"` as
        # attendance -- silently dropping Half Day (0.5) and On Leave
        # (1.0, approved absence) into the "neither present nor absent"
        # bucket. With this site's 7 Half Days and 3 On Leaves, that
        # dropped the reported rate from the true 49.1% to 43.43% for no
        # good reason. Weight statuses now:
        #   Present    -> 1.0  (full day)
        #   Work From Home -> 1.0  (where supported; counted as Present)
        #   Half Day   -> 0.5
        #   On Leave   -> 1.0  (approved absence; not absenteeism)
        #   Absent     -> 0.0
        # `effective_present` sums the weights; `attendance_rate_pct` is
        # that over `total`. The strict "Present only" count is still
        # surfaced as `present_days` for backward compat.
        totals_df = (
            period_att.aggregate(
                total=period_att.count(),
                present_strict=((period_att["status"] == "Present").cast("int").sum()),
                absent=((period_att["status"] == "Absent").cast("int").sum()),
                half_day=((period_att["status"] == "Half Day").cast("int").sum()),
                on_leave=((period_att["status"] == "On Leave").cast("int").sum()),
                work_from_home=((period_att["status"] == "Work From Home").cast("int").sum()),
            ).execute()
        )
        total = 0
        present = 0
        absent = 0
        half_day = 0
        on_leave = 0
        work_from_home = 0
        if totals_df is not None and len(totals_df):
            r = totals_df.iloc[0]
            total = int(r.get("total") or 0)
            present = int(r.get("present_strict") or 0)
            absent = int(r.get("absent") or 0)
            half_day = int(r.get("half_day") or 0)
            on_leave = int(r.get("on_leave") or 0)
            work_from_home = int(r.get("work_from_home") or 0)

        effective_present = (
            present + work_from_home + on_leave + (half_day * 0.5)
        )
        attendance_rate = (effective_present / total * 100) if total else 0

        # Late arrivals from Employee Checkin.
        # Count must reference the filtered relation (see the "belong to
        # another relation" note above), and the time-of-day check is done
        # in Python on the already-filtered count -- the SQL we send to
        # MariaDB is "all IN checkins in the period".
        late_arrivals = 0
        total_checkins = 0
        if frappe.db.table_exists("Employee Checkin"):
            ec = t("Employee Checkin")
            ec_in_period = ec.filter(
                (ec["log_type"] == "IN")
                & ec["time"].between(
                    str(self.from_date), str(self.to_date)
                )
            )
            df_late = ec_in_period.select(
                ec_in_period["time"].name("t")
            ).execute()
            if df_late is not None and len(df_late):
                # Count rows where the time-of-day is after 09:30.
                # `total_checkins` is the same column we used to count
                # `late_arrivals`, so the ratio is meaningful (late IN
                # checkins / all IN checkins in the period) rather than
                # previously dividing by unrelated attendance records.
                total_checkins = len(df_late)
                late_arrivals = int(sum(
                    1 for v in df_late["t"] if v is not None and v.time() > __import__("datetime").time(9, 30)
                ))

        late_arrival_rate = (late_arrivals / total_checkins * 100) if total_checkins else 0

        if attendance_rate < 85:
            health = "poor"
        elif attendance_rate < 92:
            health = "needs_improvement"
        elif attendance_rate < 96:
            health = "good"
        else:
            health = "excellent"
        if attendance_rate > 95:
            productivity = "high"
        elif attendance_rate > 90:
            productivity = "medium"
        else:
            productivity = "low"

        self._attendance_cache = {
            "attendance_rate_pct": round(attendance_rate, 2),
            "attendance_rate_basis": (
                f"{effective_present:g} of {total} attendance records counted as attended: "
                f"{present} present + {work_from_home} work from home + {on_leave} on approved leave + "
                f"{half_day} half days at 0.5"
            ),
            # Fully-present days only, over the same records: the figure behind "188 of 750".
            "present_rate_pct": round(present / total * 100, 2) if total else 0,
            "late_arrivals": late_arrivals,
            "late_arrival_rate_pct": round(late_arrival_rate, 2),
            "total_attendance_records": total,
            "total_in_checkins": total_checkins,
            # `present_days` is the strict Present count (back-compat).
            # The weighted effective-present is what `attendance_rate_pct`
            # is computed against -- exposed alongside so the dashboard
            # can show both numbers when they diverge.
            "present_days": present,
            "absent_days": absent,
            "half_day_days": half_day,
            "on_leave_days": on_leave,
            "work_from_home_days": work_from_home,
            "effective_present_days": round(effective_present, 2),
            "attendance_health": health,
            "productivity_indicator": productivity,
        }
        return self._attendance_cache

    def _analyze_leave(self) -> Dict[str, Any]:
        if not frappe.db.table_exists("Leave Application"):
            return {
                "total_leave_applications": 0,
                "total_leave_days": 0,
                "average_days_per_application": 0,
                "leave_utilization": "no_data",
                "leave_pattern": "no_data",
                "leave_data_note": "Leave Application table not available on this site",
            }

        la = t("Leave Application")
        period_la = la.filter(
            (la["status"] == "Approved")
            & (la["from_date"] <= str(self.to_date))
            & (la["to_date"] >= str(self.from_date))
        )

        # Aggregate must reference the filtered relation.
        totals_df = (
            period_la.aggregate(
                total=period_la.count(),
                total_days=period_la["total_leave_days"].sum(),
                avg_days=period_la["total_leave_days"].mean(),
            ).execute()
        )
        total_apps = 0
        total_days = 0
        avg_days = 0
        if totals_df is not None and len(totals_df):
            r = totals_df.iloc[0]
            total_apps = int(r.get("total") or 0)
            total_days = float(r.get("total_days") or 0)
            avg_days = float(r.get("avg_days") or 0)

        return {
            "total_leave_applications": total_apps,
            "total_leave_days": total_days,
            "average_days_per_application": round(avg_days, 1),
            "leave_utilization": "normal" if avg_days < 5 else "high",
            "leave_pattern": "healthy" if total_apps > 0 else "low_utilization",
        }

    def _analyze_workforce_composition(self) -> Dict[str, Any]:
        c = self._compressed_corpora()
        gender = c["gender_dist"]
        total = sum(g["count"] for g in gender)
        gender_ratios = {
            g["gender"]: round(g["count"] / total * 100, 1) if total else 0
            for g in gender
        }

        return {
            "department_distribution": c["department_breakdown"],
            "employment_type_distribution": c["employment_type_breakdown"],
            "gender_ratios": gender_ratios,
            "diversity_score": _shannon_normalised([g["count"] for g in gender]),
        }

    def _analyze_department_health(self) -> Dict[str, Any]:
        c = self._compressed_corpora()
        dept_hc = {d["department"]: d["count"] for d in c["department_breakdown"]}

        # Department payroll. A pay figure is None (not measured) when the department has no slips
        # or fewer than MIN_DEPARTMENT_STAFF people: with so few, the average is an individual's salary.
        payroll = self._analyze_payroll()
        dept_pr = {
            d["department"]: d
            for d in payroll.get("department_breakdown", [])
        }

        merged = {}
        for dept_name in {**dept_hc, **dept_pr}:
            headcount = dept_hc.get(dept_name, 0)
            pr = dept_pr.get(dept_name) if headcount >= MIN_DEPARTMENT_STAFF else None
            merged[dept_name] = {
                "headcount": headcount,
                "payroll_cost": float(pr["total_cost"]) if pr else None,
                "cost_per_employee": float(pr["avg_cost"]) if pr else None,
            }

        costed = {k: v for k, v in merged.items() if v["payroll_cost"] is not None}
        highest_cost_dept = max(costed.items(), key=lambda kv: kv[1]["payroll_cost"])[0] if costed else "N/A"
        largest_dept = max(merged.items(), key=lambda kv: kv[1]["headcount"])[0] if merged else "N/A"

        return {
            "department_metrics": merged,
            "highest_cost_department": highest_cost_dept,
            "largest_department": largest_dept,
            "total_departments": len(merged),
            "min_department_staff": MIN_DEPARTMENT_STAFF,
        }

    def _analyze_compensation(self) -> Dict[str, Any]:
        payroll = self._analyze_payroll()
        dept_payroll = payroll.get("department_breakdown", [])

        dept_payroll = [d for d in dept_payroll if d.get("employee_count", 0) >= MIN_DEPARTMENT_STAFF]
        if not dept_payroll:
            return {
                "median_salary": 0,
                "salary_variance": 0,
                "highest_paying_dept": "N/A",
                "lowest_paying_dept": "N/A",
                "pay_ratio": 0,
                "pay_equity_status": "no_data",
            }

        all_avg_salaries = [d["avg_cost"] for d in dept_payroll]
        overall_median = _median(all_avg_salaries)
        salary_var = _variance(all_avg_salaries)

        highest_paying = max(dept_payroll, key=lambda d: d["avg_cost"])
        lowest_paying = min(dept_payroll, key=lambda d: d["avg_cost"])
        pay_ratio = (
            highest_paying["avg_cost"] / lowest_paying["avg_cost"]
            if lowest_paying["avg_cost"]
            else 0
        )

        return {
            "median_salary": overall_median,
            "salary_variance": salary_var,
            "highest_paying_dept": highest_paying["department"],
            "lowest_paying_dept": lowest_paying["department"],
            "pay_ratio": round(pay_ratio, 2),
            "pay_equity_status": "good" if pay_ratio < 3 else "needs_review",
        }

    def _analyze_engagement(self) -> Dict[str, Any]:
        """Engagement score derived from attendance + retention + leave use.

        A transparent weighted formula, fully explained in the comments,
        rather than a learned score -- a BI dashboard shouldn't hide its
        assumptions behind a model.
        """
        att = self._analyze_attendance()
        attr = self._analyze_attrition()
        leave = self._analyze_leave()

        attendance_rate = att.get("attendance_rate_pct", 0)
        attrition_rate = attr.get("attrition_rate_pct", 0)
        leave_pattern = leave.get("average_days_per_application", 0)
        leave_apps_count = leave.get("total_leave_applications", 0)

        # Track the BUCKETED contribution from each dimension so the
        # `key_indicators` breakdown actually sums to `engagement_score`.
        # Previously the breakdown showed the raw underlying metrics
        # (attendance_rate, 100-attrition, leave pattern) which never
        # reconciled with the bucketed score -- a user could read the
        # breakdown and conclude something completely different from the
        # headline score.
        score = 0
        # Attendance contribution (40 pts)
        if attendance_rate > 95:
            score += 40
            attendance_contribution = 40
        elif attendance_rate > 90:
            score += 30
            attendance_contribution = 30
        elif attendance_rate > 85:
            score += 20
            attendance_contribution = 20
        else:
            score += 10
            attendance_contribution = 10

        # Retention contribution (40 pts, inverse)
        if attrition_rate < 5:
            score += 40
            retention_contribution = 40
        elif attrition_rate < 10:
            score += 30
            retention_contribution = 30
        elif attrition_rate < ATTRITION_HIGH_PCT:
            score += 20
            retention_contribution = 20
        else:
            score += 10
            retention_contribution = 10

        # Leave pattern contribution (20 pts).
        # Previously the formula `100 - (leave_pattern * 10)` saturated
        # at 100 whenever there were zero leave applications (avg_days=0),
        # which read as "perfect leave pattern" -- but zero leave is the
        # opposite of healthy: people aren't taking time off. Treat the
        # "no leave data" case as neutral (10 pts) rather than top score.
        if leave_apps_count == 0:
            score += 10
            leave_pattern_contribution = 10
        elif leave_pattern < 3:
            score += 20
            leave_pattern_contribution = 20
        elif leave_pattern < 5:
            score += 15
            leave_pattern_contribution = 15
        else:
            score += 10
            leave_pattern_contribution = 10

        if score < 50:
            level = "low"
        elif score < 75:
            level = "medium"
        else:
            level = "high"

        return {
            "engagement_score": score,
            "engagement_level": level,
            # Bucketed contributions -- matches `engagement_score` exactly.
            # Raw per-dimension percentages are still useful for diagnosis
            # and are returned alongside under `_raw` (prefixed with `_`
            # so frontend consumers that only look at the top-level keys
            # are not affected).
            "key_indicators": {
                "attendance_contribution": attendance_contribution,
                "retention_contribution": retention_contribution,
                "leave_pattern_contribution": leave_pattern_contribution,
            },
            "_raw": {
                "attendance_rate_pct": attendance_rate,
                "retention_rate_pct": max(0, 100 - attrition_rate),
                "leave_pattern_days": leave_pattern,
                "leave_applications_count": leave_apps_count,
            },
        }


    def _predict_attrition_risk(self) -> Dict[str, Any]:
        """Transparent risk score: each factor adds a documented weight.
        Not a learned model -- a BI dashboard wants an explainable
        heuristic, not a black box."""
        attr = self._analyze_attrition()
        att = self._analyze_attendance()

        current_attrition = attr.get("attrition_rate_pct", 0)
        attendance_rate = att.get("attendance_rate_pct", 0)

        risk_factors: List[str] = []
        risk_score = 0
        # Make "Critical" a strict superset of "High": when attrition is
        # above 20, only the Critical branch fires (otherwise the same
        # underlying condition was contributing 30+25=55 points from
        # itself and showing up twice in `risk_factors` as both "High"
        # and "Critical" -- misleading). Same idea for attendance vs
        # engagement-style buckets elsewhere.
        if current_attrition > ATTRITION_CRITICAL_PCT:
            risk_factors.append("Critical attrition levels")
            risk_score += 55  # was 30+25 stacked; same single condition
        elif current_attrition > ATTRITION_HIGH_PCT:
            risk_factors.append("High current attrition rate")
            risk_score += 30
        if attendance_rate < 90:
            risk_factors.append("Low attendance rate")
            risk_score += 20


        # Forecast (FC): the period's actual rate (AC) nudged by a documented
        # heuristic factor, not a fitted model. Linear, no model needed.
        predicted_attrition = current_attrition
        if risk_score > 50:
            predicted_attrition *= 1.2
        elif risk_score > 30:
            predicted_attrition *= 1.1

        if risk_score > 50:
            risk_level = "high"
        elif risk_score > 30:
            risk_level = "medium"
        else:
            risk_level = "low"

        return {
            "risk_level": risk_level,
            "risk_score": risk_score,
            "risk_factors": risk_factors,
            "current_attrition_rate": round(current_attrition, 2),
            "predicted_attrition_rate": round(predicted_attrition, 2),
            "predicted_attrition_basis": _("Forecast: the {0} attrition rate scaled by x{1} (risk score {2}); a heuristic, not a fitted model").format(
                attr.get("period_label"), round(predicted_attrition / current_attrition, 1) if current_attrition else 1.0, risk_score
            ),
            "recommended_actions": self._attrition_recommendations(risk_level),
        }

    @staticmethod
    def _attrition_recommendations(risk_level: str) -> List[str]:
        if risk_level == "high":
            return [
                "Implement immediate retention bonuses",
                "Conduct urgent employee satisfaction survey",
                "Review and improve management practices",
                "Accelerate career development programs",
            ]
        if risk_level == "medium":
            return [
                "Enhance employee engagement initiatives",
                "Review compensation competitiveness",
                "Improve internal communication",
                "Strengthen performance management",
            ]
        return [
            "Maintain current retention strategies",
            "Continue monitoring engagement metrics",
            "Regular check-ins with high performers",
        ]

    def _forecast_hiring_needs(self) -> Dict[str, Any]:
        hc = self._analyze_headcount()
        attr = self._analyze_attrition()

        current_headcount = hc.get("total_employees", 0)
        net_growth = hc.get("net_growth", 0)
        attrition_rate = attr.get("attrition_rate_pct", 0)

        # Forecast (FC) of next quarter. The rate and the growth are those of the
        # selected period, so both are scaled from the period length to a
        # quarter; assuming a 12-month window made YTD and custom periods wrong.
        days = max(1, (self.to_date - self.from_date).days + 1)
        factor = QUARTER_DAYS / days
        projected_exits = int(attrition_rate / 100 * factor * current_headcount)
        projected_growth_hires = max(0, int(net_growth * factor))
        total_hiring_need = projected_exits + projected_growth_hires

        return {
            "projected_exits_next_quarter": projected_exits,
            "growth_based_hiring": projected_growth_hires,
            "total_hiring_need": total_hiring_need,
            "hiring_urgency": "high" if total_hiring_need > current_headcount * 0.1 else "normal",
            "period_days": days,
            "exits_in_period": attr.get("total_exits", 0),
            "projection_basis": _("Forecast: the {0} rate ({1} days) scaled to one quarter").format(attr.get("period_label"), days),
        }

    def _workforce_plan(self) -> Dict[str, Any]:
        """Approved positions against the people filled, from the Staffing Plans in force today.

        Approved is ``number_of_positions`` on each row of every submitted Staffing Plan whose
        window holds today (the doctype has no status field: submitted is its active state).
        A plan with a department speaks for that department; a plan without one speaks for the
        designation across the company. Filled is active Employees with the same designation
        (and department when the plan names one). The gap is approved minus filled, so a
        negative gap is an over-filled position. Every figure is None, never 0, when no plan
        is in force, and ``note`` says why.
        """
        none = {
            "available": False, "plans": [], "rows": [],
            "approved_positions": None, "filled_positions": None,
            "open_positions": None, "over_filled": None,
        }
        if not (frappe.db.table_exists("Staffing Plan") and frappe.db.table_exists("Staffing Plan Detail")):
            return {**none, "note": _("Staffing Plan is not available on this site (HRMS is not installed or not migrated).")}
        if not frappe.has_permission("Staffing Plan", "read"):
            return {**none, "note": _("You do not have access to Staffing Plans.")}

        today = date.today()
        sp = t("Staffing Plan")
        if self.company:
            sp = sp.filter(sp["company"] == self.company)
        submitted = sp.filter(sp["docstatus"] == 1)
        in_force = submitted.filter(
            (submitted["from_date"] <= str(today)) & (submitted["to_date"] >= str(today))
        )
        plans_df = in_force.select(
            "name", "department", "from_date", "to_date"
        ).order_by("from_date").execute()

        if plans_df is None or not len(plans_df):
            ends = submitted.aggregate(
                last_end=submitted["to_date"].max(), next_start=submitted["from_date"].min(),
                n=submitted.count(),
            ).execute()
            r = ends.iloc[0]
            if not int(r.get("n") or 0):
                note = _("No submitted Staffing Plan exists. Create and submit one in HR, under Staffing Plan.")
            else:
                past = _as_date(r.get("last_end"))
                note = (
                    _("No submitted Staffing Plan covers today; the latest ended on {0}.").format(past)
                    if past and past < today
                    else _("No submitted Staffing Plan covers today; the next starts on {0}.").format(_as_date(r.get("next_start")))
                )
            return {**none, "note": note}

        plans = [
            {
                "name": p["name"],
                "department": _text_or_none(p.get("department")),
                "from_date": _as_date(p["from_date"]).isoformat(),
                "to_date": _as_date(p["to_date"]).isoformat(),
            }
            for p in plans_df.to_dict("records")
        ]
        by_plan = {p["name"]: p for p in plans}

        spd = t("Staffing Plan Detail")
        spd = spd.filter(spd["parent"].isin(list(by_plan)))
        detail_df = spd.select("parent", "designation", "number_of_positions").execute()
        positions = [
            {
                "department": by_plan[d["parent"]]["department"],
                "designation": _text_or_none(d.get("designation")),
                "positions": int(d.get("number_of_positions") or 0),
            }
            for d in (detail_df.to_dict("records") if detail_df is not None else [])
            if d.get("designation") not in (None, "") and d["parent"] in by_plan
        ]

        employee = t("Employee")
        active = employee.filter(employee["status"] == "Active")
        if self.company:
            active = active.filter(active["company"] == self.company)
        staff_df = (
            active.group_by([active["department"].name("department"), active["designation"].name("designation")])
            .aggregate(count=active.count())
            .execute()
        )
        staff = [
            {"department": _text_or_none(s.get("department")), "designation": _text_or_none(s.get("designation")), "count": int(s.get("count") or 0)}
            for s in (staff_df.to_dict("records") if staff_df is not None else [])
        ]

        gaps = workforce_gaps(positions, staff)
        if not gaps["rows"]:
            return {**none, "plans": plans, "note": _("The Staffing Plan in force has no designation rows.")}
        return {"available": True, "plans": plans, "note": None, **gaps}

    def _generate_hr_recommendations(self) -> List[Dict[str, Any]]:
        attr = self._analyze_attrition()
        att = self._analyze_attendance()
        hc = self._analyze_headcount()

        recs: List[Dict[str, Any]] = []
        if attr.get("attrition_rate_pct", 0) > ATTRITION_HIGH_PCT:
            recs.append({
                "priority": "high",
                "category": "Retention",
                "title": "Address High Attrition Rate",
                "description": f"Current attrition rate is {attr.get('attrition_rate_pct', 0)}%.",
                "actions": ["Conduct exit interviews", "Review compensation", "Improve management training"],
            })
        if att.get("attendance_rate_pct", 0) < 92 and att.get("attendance_rate_pct", 0) > 0:
            recs.append({
                "priority": "medium",
                "category": "Engagement",
                "title": "Improve Attendance Rates",
                "description": f"Attendance rate of {att.get('attendance_rate_pct', 0)}% indicates engagement issues.",
                "actions": ["Review attendance policy", "Address work-life balance", "Implement flexible working"],
            })
        if hc.get("net_growth", 0) < 0:
            recs.append({
                "priority": "medium",
                "category": "Growth",
                "title": "Address Negative Headcount Growth",
                "description": "Net headcount reduction may impact business growth.",
                "actions": ["Accelerate hiring", "Improve retention", "Review workforce planning"],
            })
        return recs

    def _compress_for_chat(self) -> Dict[str, Any]:
        """Smaller payload for the chat agent. Same numbers, fewer keys."""
        return {
            "headcount_metrics": self._analyze_headcount(),
            "attrition_metrics": self._analyze_attrition(),
            "payroll_metrics": self._analyze_payroll(),
            "attendance_metrics": self._analyze_attendance(),
            "engagement_indicators": self._analyze_engagement(),
            "workforce_composition": self._analyze_workforce_composition(),
            "department_health": self._analyze_department_health(),
            "compensation_analysis": self._analyze_compensation(),
            "hiring_forecast": self._forecast_hiring_needs(),
            "recommendations": self._generate_hr_recommendations(),
            "period": self.period,
        }


# ────────────────────────────────────────────────────────────────────────────
# Backward-compatible module-level API functions
# ────────────────────────────────────────────────────────────────────────────


def get_hr_overview(period: str = "YTD") -> Dict[str, Any]:
    """Module-level convenience wrapper matching the old API."""
    return HRIntelligence(period=period).train()


def get_headcount_analytics(period: str = "YTD") -> Dict[str, Any]:
    return HRIntelligence(period=period)._analyze_headcount()


# `ibis` is imported at module bottom so the `desc` helper used in the
# ranking/order_by clauses above is resolvable. We only use ibis for
# pure desc, so the import is local to keep the public surface small.
import ibis
