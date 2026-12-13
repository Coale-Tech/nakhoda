"""
Executive Reports Module

Provides automated executive report generation and delivery system
with PDF export, email scheduling, and customizable report templates.
"""

import frappe
from frappe.utils import nowdate, now_datetime, validate_email_address
from weasyprint import HTML
from datetime import datetime, date, timedelta
from typing import Dict, List, Any, Optional
import logging
import os
import tempfile
from jinja2 import Template

from nakhoda.intelligence.ibis_source import base_currency, default_company, plain_money
from nakhoda.intelligence.permissions import permitted_company

logger = logging.getLogger(__name__)


_METRIC_PERIOD = {"daily": "month to date", "weekly": "quarter to date", "monthly": "year to date"}


def key_metrics_meta(report_type: str, currency: str) -> Dict[str, Dict[str, str]]:
    """Label and format of each `key_metrics` entry, so pages do not guess units or periods.

    Revenue and cash flow cover the report's executive window (daily MTD, weekly QTD, monthly YTD);
    the other figures are current values.
    """
    kind = next((k for k in _METRIC_PERIOD if str(report_type).lower().startswith(k)), "daily")
    window = _METRIC_PERIOD[kind]
    return {
        "business_health_score": {"label": "Business health score (0-100)", "format": "score"},
        "revenue": {"label": f"Revenue, {window}, {currency}", "format": "money"},
        "cash_flow": {"label": f"Net cash flow, {window}, {currency}", "format": "money"},
        "oee_score": {"label": "Overall equipment effectiveness, %", "format": "percent"},
        "lead_count": {"label": "Leads", "format": "count"},
        "employee_count": {"label": "Employees", "format": "count"},
        "critical_alerts": {"label": "Critical alerts", "format": "count"},
    }


class ExecutiveReports:
    """
    Executive Reports system for automated generation and delivery
    of C-suite level business intelligence reports.
    """
    
    def __init__(self):
        self.today = nowdate()
        self.current_month_start = datetime.now().replace(day=1).date()
        self.current_quarter_start = self._get_quarter_start()
        self.current_year_start = datetime.now().replace(month=1, day=1).date()
        self.currency = base_currency(permitted_company({}) or default_company())

    def _money(self, value: float) -> str:
        """Narrative money in the dashboards' format (`₹34,69,659`, `$3,469,659`), not `{currency} {x:,.0f}`."""
        return plain_money(value, self.currency)

    def _get_quarter_start(self) -> date:
        """Get the start date of current quarter"""
        current_month = datetime.now().month
        quarter_start_month = ((current_month - 1) // 3) * 3 + 1
        return datetime.now().replace(month=quarter_start_month, day=1).date()

    def _sales_date_filter(self, period: str) -> str:
        """Map the MTD/QTD/YTD tokens the other intelligence modules use to a
        `sales_intelligence.get_sales_intelligence` date_filter (custom:start:end,
        or its own "ytd" preset). It does not understand MTD/QTD tokens and
        silently falls back to a 365-day window for any unrecognised string --
        which is what every caller here got: `get_sales_intelligence()` was
        called with no date_filter at all, so "Daily revenue" in the daily
        report and "Period revenue" in the weekly report were both actually
        trailing-12-months revenue, identical to the monthly report's figure.
        """
        if period == "MTD":
            return f"custom:{self.current_month_start}:{self.today}"
        if period == "QTD":
            return f"custom:{self.current_quarter_start}:{self.today}"
        from nakhoda.intelligence.hr_intelligence import _period_start_date
        return f"custom:{_period_start_date('YTD')}:{self.today}"
    
    def _window(self, period: str) -> str:
        """ISO start..end of an MTD/QTD/YTD figure window; the data is cumulative to today, not the last 7 days."""
        from nakhoda.intelligence.hr_intelligence import _period_start_date

        return f"{_period_start_date(period)}..{self.today}"

    def generate_daily_executive_report(self) -> Dict[str, Any]:
        """Generate daily executive summary report"""
        try:
            logger.info("Generating daily executive report...")
            
            report_data = self._collect_daily_intelligence_data()
            
            report_content = {
                "report_type": "Daily Executive Summary",
                "generated_at": now_datetime(),
                "report_date": self.today,
                "period_covered": f"Month to date, {self._window('MTD')}",
                
                "executive_summary": self._generate_daily_executive_summary(report_data),
                
                "key_metrics": (key_metrics := self._extract_daily_key_metrics(report_data)),
                "key_metrics_target": self._key_metrics_target(key_metrics, report_data, "MTD"),
                "key_metrics_py": self._key_metrics_py(key_metrics, report_data, "MTD"),
                
                "alerts": self._identify_daily_alerts(report_data),
                
                "action_items": self._generate_daily_action_items(report_data),
                
                "performance_highlights": self._extract_performance_highlights(report_data),
                
                "detailed_data": report_data
            }
            
            pdf_path = self._generate_pdf_report(report_content, "daily")
            
            report_record = self._save_report_record(report_content, pdf_path, "daily")
            
            logger.info(f"Daily executive report generated successfully: {report_record.name}")
            
            return {
                "success": True,
                "report_name": report_record.name,
                "report_path": report_record.pdf_file,
                "report_data": report_content
            }
            
        except Exception as e:
            logger.error(f"Error generating daily executive report: {e}")
            return {"success": False, "error": str(e)}
    
    def generate_weekly_executive_report(self) -> Dict[str, Any]:
        """Generate weekly executive summary report"""
        try:
            logger.info("Generating weekly executive report...")
            
            week_end = datetime.now().date()
            week_start = week_end - timedelta(days=7)
            
            report_data = self._collect_weekly_intelligence_data(week_start, week_end)
            
            report_content = {
                "report_type": "Weekly Executive Summary",
                "generated_at": now_datetime(),
                "report_date": week_end,
                "period_covered": f"Quarter to date, {self._window('QTD')}",
                
                "executive_summary": self._generate_weekly_executive_summary(report_data),

                "key_metrics": (key_metrics := self._extract_daily_key_metrics(report_data)),
                "key_metrics_target": self._key_metrics_target(key_metrics, report_data, "QTD"),
                "key_metrics_py": self._key_metrics_py(key_metrics, report_data, "QTD"),
                
                "weekly_performance": self._analyze_weekly_performance(report_data),
                
                "trends_analysis": self._analyze_weekly_trends(report_data),
                
                "strategic_recommendations": self._generate_weekly_recommendations(report_data),
                
                "department_highlights": self._extract_department_highlights(report_data),
                
                "goals_review": self._review_weekly_goals(report_data),
                
                "detailed_data": report_data
            }
            
            pdf_path = self._generate_pdf_report(report_content, "weekly")
            
            report_record = self._save_report_record(report_content, pdf_path, "weekly")
            
            logger.info(f"Weekly executive report generated successfully: {report_record.name}")
            
            return {
                "success": True,
                "report_name": report_record.name,
                "report_path": report_record.pdf_file,
                "report_data": report_content
            }
            
        except Exception as e:
            logger.error(f"Error generating weekly executive report: {e}")
            return {"success": False, "error": str(e)}
    
    def generate_monthly_executive_report(self) -> Dict[str, Any]:
        """Generate monthly executive summary report"""
        try:
            logger.info("Generating monthly executive report...")
            
            month_end = datetime.now().date()
            month_start = month_end.replace(day=1)
            
            report_data = self._collect_monthly_intelligence_data(month_start, month_end)
            
            report_content = {
                "report_type": "Monthly Executive Summary",
                "generated_at": now_datetime(),
                "report_date": month_end,
                "period_covered": f"Year to date, {self._window('YTD')}",
                
                "executive_summary": self._generate_monthly_executive_summary(report_data),
                
                "business_health": self._assess_monthly_business_health(report_data),
                
                "financial_performance": self._analyze_monthly_financial_performance(report_data),
                
                "operational_excellence": self._analyze_monthly_operations(report_data),
                
                "strategic_progress": self._review_strategic_initiatives(report_data),
                
                "market_analysis": self._analyze_market_position(report_data),
                
                "risk_assessment": self._assess_monthly_risks(report_data),
                
                "forward_outlook": self._generate_forward_outlook(report_data),
                
                "board_summary": self._generate_board_summary(report_data),

                "key_metrics": (key_metrics := self._extract_daily_key_metrics(report_data)),
                "key_metrics_target": self._key_metrics_target(key_metrics, report_data, "YTD"),
                "key_metrics_py": self._key_metrics_py(key_metrics, report_data, "YTD"),
                
                "detailed_data": report_data
            }
            
            pdf_path = self._generate_pdf_report(report_content, "monthly")
            
            report_record = self._save_report_record(report_content, pdf_path, "monthly")
            
            logger.info(f"Monthly executive report generated successfully: {report_record.name}")
            
            return {
                "success": True,
                "report_name": report_record.name,
                "report_path": report_record.pdf_file,
                "report_data": report_content
            }
            
        except Exception as e:
            logger.error(f"Error generating monthly executive report: {e}")
            return {"success": False, "error": str(e)}
    
    def _collect_daily_intelligence_data(self) -> Dict[str, Any]:
        """Collect daily intelligence data from all modules"""
        try:
            data = {}
            
            try:
                from nakhoda.intelligence.executive_intelligence import ExecutiveIntelligence
                exec_intel = ExecutiveIntelligence()
                data["executive"] = exec_intel.get_executive_summary("MTD")
            except Exception as e:
                logger.warning(f"Could not load executive intelligence: {e}")
                data["executive"] = {}
            
            try:
                from nakhoda.intelligence.sales_intelligence import get_sales_intelligence
                data["sales"] = get_sales_intelligence(date_filter=self._sales_date_filter("MTD"))
            except Exception as e:
                logger.warning(f"Could not load sales intelligence: {e}")
                data["sales"] = {}
            
            try:
                from nakhoda.intelligence.financial_intelligence import FinancialIntelligence
                fin_intel = FinancialIntelligence()
                data["financial"] = fin_intel.predict()
            except Exception as e:
                logger.warning(f"Could not load financial intelligence: {e}")
                data["financial"] = {}
            
            try:
                from nakhoda.intelligence.hr_intelligence import HRIntelligence
                hr_intel = HRIntelligence()
                data["hr"] = hr_intel.get_hr_overview("MTD")
            except Exception as e:
                logger.warning(f"Could not load HR intelligence: {e}")
                data["hr"] = {}
            
            try:
                from nakhoda.intelligence.manufacturing_intelligence import ManufacturingIntelligence
                mfg_intel = ManufacturingIntelligence()
                data["manufacturing"] = mfg_intel.get_manufacturing_overview("MTD")
            except Exception as e:
                logger.warning(f"Could not load manufacturing intelligence: {e}")
                data["manufacturing"] = {}
            
            try:
                from nakhoda.intelligence.marketing_intelligence import MarketingIntelligence
                mkt_intel = MarketingIntelligence()
                data["marketing"] = mkt_intel.get_marketing_overview("MTD")
            except Exception as e:
                logger.warning(f"Could not load marketing intelligence: {e}")
                data["marketing"] = {}
            
            return data
            
        except Exception as e:
            logger.error(f"Error collecting daily intelligence data: {e}")
            return {}
    
    def _collect_weekly_intelligence_data(self, week_start: date, week_end: date) -> Dict[str, Any]:
        """Collect weekly intelligence data"""
        # For weekly reports, use QTD data
        return self._collect_intelligence_data_for_period("QTD")
    
    def _collect_monthly_intelligence_data(self, month_start: date, month_end: date) -> Dict[str, Any]:
        """Collect monthly intelligence data"""
        # For monthly reports, use YTD data
        return self._collect_intelligence_data_for_period("YTD")
    
    def _collect_intelligence_data_for_period(self, period: str) -> Dict[str, Any]:
        """Helper method to collect intelligence data for a specific period"""
        try:
            data = {}
            
            try:
                from nakhoda.intelligence.executive_intelligence import ExecutiveIntelligence
                exec_intel = ExecutiveIntelligence()
                data["executive"] = exec_intel.get_executive_summary(period)
            except:
                data["executive"] = {}
            
            try:
                from nakhoda.intelligence.sales_intelligence import get_sales_intelligence
                data["sales"] = get_sales_intelligence(date_filter=self._sales_date_filter(period))
            except Exception:
                data["sales"] = {}
            
            try:
                from nakhoda.intelligence.financial_intelligence import FinancialIntelligence
                fin_intel = FinancialIntelligence()
                data["financial"] = fin_intel.predict()
            except:
                data["financial"] = {}
            
            try:
                from nakhoda.intelligence.hr_intelligence import HRIntelligence
                hr_intel = HRIntelligence()
                data["hr"] = hr_intel.get_hr_overview(period)
            except Exception:
                data["hr"] = {}
            
            try:
                from nakhoda.intelligence.manufacturing_intelligence import ManufacturingIntelligence
                mfg_intel = ManufacturingIntelligence()
                data["manufacturing"] = mfg_intel.get_manufacturing_overview(period)
            except:
                data["manufacturing"] = {}
            
            try:
                from nakhoda.intelligence.marketing_intelligence import MarketingIntelligence
                mkt_intel = MarketingIntelligence()
                data["marketing"] = mkt_intel.get_marketing_overview(period)
            except Exception:
                data["marketing"] = {}
            
            return data
            
        except Exception as e:
            logger.error(f"Error collecting intelligence data for period {period}: {e}")
            return {}
    
    def _generate_daily_executive_summary(self, report_data: Dict[str, Any]) -> str:
        """Generate executive summary for daily report"""
        try:
            summary_points = []
            
            exec_data = report_data.get("executive", {})
            business_health = exec_data.get("business_health_score", {})
            if business_health and business_health.get("overall_score") is not None:
                score = business_health["overall_score"]
                summary_points.append(f"Business health score: {score}/100")
            
            sales_data = report_data.get("sales") or {}
            sales_metrics = sales_data.get("summary") or sales_data.get("revenue_metrics") or {}
            revenue = sales_metrics.get("total_revenue")
            if revenue is not None:
                summary_points.append(f"Revenue, month to date: {self._money(revenue)}")

            burn = ((report_data.get("financial") or {}).get("cash_flow") or {}).get("net_burn_rate")
            if burn is not None:
                summary_points.append(f"Net cash flow: {self._money(-burn)}")
            
            mfg_data = report_data.get("manufacturing", {})
            oee_data = mfg_data.get("oee_analysis", {})
            if oee_data.get("oee_score_pct") is not None:
                oee_score = oee_data["oee_score_pct"]
                summary_points.append(f"Manufacturing OEE: {oee_score}%")
            
            if summary_points:
                summary = "Daily Business Snapshot: " + " | ".join(summary_points)
            else:
                summary = "Daily executive report generated with available business intelligence data."
            
            return summary
            
        except Exception as e:
            logger.error(f"Error generating daily executive summary: {e}")
            return "Daily executive summary generated."
    
    def _generate_weekly_executive_summary(self, report_data: Dict[str, Any]) -> str:
        """Generate executive summary for weekly report from real report_data figures."""
        try:
            summary_points = []

            exec_data = report_data.get("executive", {})
            business_health = exec_data.get("business_health_score", {})
            if business_health and business_health.get("overall_score") is not None:
                score = business_health["overall_score"]
                summary_points.append(f"Business health score: {score}/100")

            sales_summary = (report_data.get("sales") or {}).get("summary") or {}
            revenue = sales_summary.get("total_revenue")
            if revenue is not None:
                summary_points.append(f"Revenue, quarter to date: {self._money(revenue)}")

            burn = ((report_data.get("financial") or {}).get("cash_flow") or {}).get("net_burn_rate")
            if burn is not None:
                summary_points.append(f"Net cash flow: {self._money(-burn)}")

            mfg_data = report_data.get("manufacturing", {})
            oee_data = mfg_data.get("oee_analysis", {})
            if oee_data.get("oee_score_pct") is not None:
                oee_score = oee_data["oee_score_pct"]
                summary_points.append(f"Manufacturing OEE: {oee_score}%")

            if summary_points:
                summary = "Weekly Business Snapshot: " + " | ".join(summary_points)
            else:
                summary = "Weekly executive report generated with available business intelligence data."

            return summary

        except Exception as e:
            logger.error(f"Error generating weekly executive summary: {e}")
            return "Weekly executive summary covering business performance, trends, and strategic insights."

    def _generate_monthly_executive_summary(self, report_data: Dict[str, Any]) -> str:
        """Generate executive summary for monthly report from real report_data figures."""
        try:
            summary_points = []

            exec_data = report_data.get("executive", {})
            business_health = exec_data.get("business_health_score", {})
            if business_health and business_health.get("overall_score") is not None:
                score = business_health["overall_score"]
                summary_points.append(f"Business health score: {score}/100")

            sales_summary = (report_data.get("sales") or {}).get("summary") or {}
            revenue = sales_summary.get("total_revenue")
            if revenue is not None:
                summary_points.append(f"Revenue, year to date: {self._money(revenue)}")

            burn = ((report_data.get("financial") or {}).get("cash_flow") or {}).get("net_burn_rate")
            if burn is not None:
                summary_points.append(f"Net cash flow: {self._money(-burn)}")

            mfg_data = report_data.get("manufacturing", {})
            oee_data = mfg_data.get("oee_analysis", {})
            if oee_data.get("oee_score_pct") is not None:
                oee_score = oee_data["oee_score_pct"]
                summary_points.append(f"Manufacturing OEE: {oee_score}%")

            if summary_points:
                summary = "Monthly Business Snapshot: " + " | ".join(summary_points)
            else:
                summary = "Monthly executive report generated with available business intelligence data."

            return summary

        except Exception as e:
            logger.error(f"Error generating monthly executive summary: {e}")
            return "Monthly executive summary providing comprehensive business performance analysis and strategic recommendations."
    
    def _extract_daily_key_metrics(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Key metrics across departments. A figure the sources did not return stays None (printed as missing), never 0."""
        try:
            key_metrics: Dict[str, Any] = {
                "business_health_score": None,
                "revenue": None,
                "cash_flow": None,
                "oee_score": None,
                "lead_count": None,
                "employee_count": None,
                "critical_alerts": None,
            }

            exec_data = report_data.get("executive") or {}
            key_metrics["business_health_score"] = (exec_data.get("business_health_score") or {}).get("overall_score")
            if "alerts" in exec_data:
                key_metrics["critical_alerts"] = sum(
                    1 for a in exec_data.get("alerts") or [] if a.get("severity") == "critical"
                )

            sales_metrics = (report_data.get("sales") or {}).get("summary") or {}
            key_metrics["revenue"] = sales_metrics.get("total_revenue")

            burn = ((report_data.get("financial") or {}).get("cash_flow") or {}).get("net_burn_rate")
            if burn is not None:
                key_metrics["cash_flow"] = -burn

            oee_data = (report_data.get("manufacturing") or {}).get("oee_analysis") or {}
            key_metrics["oee_score"] = oee_data.get("oee_score_pct")

            lead_metrics = (report_data.get("marketing") or {}).get("lead_metrics") or {}
            key_metrics["lead_count"] = lead_metrics.get("total_leads")

            headcount = (report_data.get("hr") or {}).get("headcount_metrics") or {}
            key_metrics["employee_count"] = headcount.get("total_employees")

            return key_metrics

        except Exception as e:
            logger.error(f"Error extracting daily key metrics: {e}")
            return {}
    
    def _key_metrics_target(self, key_metrics: Dict[str, Any], report_data: Dict[str, Any], period: str) -> Dict[str, Any]:
        """Per key metric, the target the app already holds; None where it holds none.

        Health score: the dashboard's green threshold. OEE: the Executive KPI target. Revenue: the
        submitted Income Budgets over the report window."""
        from nakhoda.intelligence.executive_intelligence import HEALTH_SCORE_TARGET, revenue_plan_for_window
        from nakhoda.intelligence.hr_intelligence import _period_start_date

        targets: Dict[str, Any] = dict.fromkeys(key_metrics)
        exec_data = report_data.get("executive") or {}
        if key_metrics.get("business_health_score") is not None:
            targets["business_health_score"] = HEALTH_SCORE_TARGET
        oee = ((exec_data.get("kpis") or {}).get("manufacturing") or {}).get("oee") or {}
        if key_metrics.get("oee_score") is not None:
            targets["oee_score"] = oee.get("target")
        try:
            targets["revenue"] = revenue_plan_for_window(_period_start_date(period), date.today())
        except Exception as e:
            logger.warning(f"Could not load revenue plan: {e}")
        return targets

    def _key_metrics_py(self, key_metrics: Dict[str, Any], report_data: Dict[str, Any], period: str) -> Dict[str, Any]:
        """Per key metric, the same figure over the same days one year earlier; None when it cannot be recomputed.

        Revenue and leads are recounted on the shifted window, employees come from the HR payload's own
        prior-year headcount point. Health score, cash flow, OEE and alerts are point-in-time and have no history."""
        from frappe.utils import add_days, add_years
        from nakhoda.intelligence.executive_intelligence import revenue_for_window
        from nakhoda.intelligence.hr_intelligence import _period_start_date
        from nakhoda.intelligence.ibis_source import company_filter, t

        prior: Dict[str, Any] = dict.fromkeys(key_metrics)
        start, end = add_years(_period_start_date(period), -1), add_years(date.today(), -1)
        try:
            prior["revenue"] = revenue_for_window(start, end)
        except Exception as e:
            logger.warning(f"Could not load prior-year revenue: {e}")
        try:
            lead = company_filter(t("Lead"), permitted_company({}) or default_company())
            lead = lead.filter(lead["creation"] >= str(start), lead["creation"] < str(add_days(end, 1)))
            prior["lead_count"] = int(lead.aggregate(n=lead.count()).execute()["n"][0]) or None
        except Exception as e:
            logger.warning(f"Could not load prior-year leads: {e}")
        points = ((report_data.get("hr") or {}).get("headcount_metrics") or {}).get("headcount_trend_prior") or []
        prior["employee_count"] = (points[-1].get("headcount") or None) if points else None
        return prior

    def _identify_daily_alerts(self, report_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Identify alerts and exceptions that need attention"""
        try:
            alerts = []
            
            exec_data = report_data.get("executive", {})
            health_score = exec_data.get("business_health_score") or {}
            if health_score:
                overall_score = health_score.get("overall_score")
                if overall_score is not None and overall_score < 70:
                    alerts.append({
                        "priority": "high",
                        "type": "Business Health",
                        "message": f"Business health score has dropped to {overall_score}/100",
                        "action_required": "Review departmental performance metrics"
                    })
            
            fin_data = report_data.get("financial", {})
            cash_flow = fin_data.get("cash_flow", {})
            if cash_flow:
                net_flow = -(cash_flow.get("net_burn_rate") or 0)
                if net_flow < 0:
                    alerts.append({
                        "priority": "high",
                        "type": "Cash Flow",
                        "message": f"Negative cash flow: {self._money(net_flow)}",
                        "action_required": "Review receivables and payables"
                    })
            
            mfg_data = report_data.get("manufacturing", {})
            oee_data = mfg_data.get("oee_analysis", {})
            if oee_data.get("oee_score_pct") is not None:
                oee_score = oee_data["oee_score_pct"]
                if oee_score < 60:
                    alerts.append({
                        "priority": "medium",
                        "type": "Manufacturing",
                        "message": f"Low OEE score: {oee_score}%",
                        "action_required": "Review production efficiency"
                    })
            
            sales_data = report_data.get("sales", {})
            sales_metrics = sales_data.get("summary", {})
            if sales_metrics:
                growth_rate = sales_metrics.get("revenue_growth_rate") or sales_metrics.get("mom_growth", 0)
                if growth_rate < -10:  # Decline > 10%
                    alerts.append({
                        "priority": "high",
                        "type": "Sales",
                        "message": f"Revenue declining: {growth_rate}%",
                        "action_required": "Investigate sales performance"
                    })
            
            return alerts
            
        except Exception as e:
            logger.error(f"Error identifying daily alerts: {e}")
            return []
    
    def _generate_daily_action_items(self, report_data: Dict[str, Any]) -> List[str]:
        """Generate action items based on daily performance"""
        try:
            action_items = []
            
            alerts = self._identify_daily_alerts(report_data)
            
            for alert in alerts:
                if alert.get("priority") == "high":
                    action_items.append(f"URGENT: {alert.get('action_required')}")
                else:
                    action_items.append(alert.get("action_required"))
            
            if not action_items:
                action_items.append("Review daily performance metrics")
                action_items.append("Monitor key business indicators")
                action_items.append("Prepare for team check-ins")
            
            return action_items
            
        except Exception as e:
            logger.error(f"Error generating daily action items: {e}")
            return ["Review daily business performance"]
    
    def _extract_performance_highlights(self, report_data: Dict[str, Any]) -> List[str]:
        """Extract performance highlights from daily data"""
        try:
            highlights = []
            
            exec_data = report_data.get("executive", {})
            health_score = exec_data.get("business_health_score") or {}
            if health_score:
                score = health_score.get("overall_score")
                if score is not None and score >= 80:
                    highlights.append(f"Strong business health score: {score}/100")
            
            sales_data = report_data.get("sales", {})
            if sales_data.get("summary", {}):
                highlights.append("Sales performance tracking on target")
            
            mfg_data = report_data.get("manufacturing", {})
            oee_data = mfg_data.get("oee_analysis", {})
            if oee_data:
                oee_score = oee_data.get("oee_score_pct", 0)
                if oee_score >= 85:
                    highlights.append(f"Excellent manufacturing efficiency: {oee_score}% OEE")
            
            if not highlights:
                highlights.append("Business operations running smoothly")
            
            return highlights
            
        except Exception as e:
            logger.error(f"Error extracting performance highlights: {e}")
            return ["Daily business operations completed"]
    
    def _analyze_weekly_performance(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze weekly performance trends from real report data."""
        try:
            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue = sales_summary.get("total_revenue", 0) or 0
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            net_margin = fin_overview.get("net_margin")
            ytd_profit = fin_overview.get("ytd_profit", 0) or 0

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0
            prod = mfg.get("production_metrics", {})
            prod_growth = prod.get("monthly_growth_rate", 0) or 0

            def trend(value: float, good: float = 5, bad: float = -5) -> str:
                if value > good:
                    return "positive"
                if value < bad:
                    return "negative"
                return "stable"

            return {
                "revenue_trend": trend(revenue_growth, 10, -5),
                "efficiency_trend": trend(prod_growth, 5, -5) if prod else "no_data",
                "cost_trend": "stable" if net_margin is None else trend(net_margin, 15, 5),
                "overall_assessment": trend(revenue_growth, 10, -10),
                "revenue": revenue,
                "revenue_growth_rate": revenue_growth,
                "oee_score": oee_score,
                "net_margin": net_margin,
                "ytd_profit": ytd_profit,
            }
        except Exception as e:
            logger.error(f"Error analyzing weekly performance: {e}")
            return {"revenue_trend": "stable", "efficiency_trend": "no_data", "cost_trend": "stable", "overall_assessment": "stable"}

    def _analyze_weekly_trends(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze weekly business trends from real data."""
        try:
            key_trends = []
            opportunities = []
            risks = []

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue = sales_summary.get("total_revenue", 0) or 0
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0
            if revenue:
                key_trends.append(f"Period revenue: {self._money(revenue)}")
            if revenue_growth:
                direction = "up" if revenue_growth > 0 else "down"
                key_trends.append(f"Revenue growth {direction} {revenue_growth:.1f}%")

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            monthly_trend = fin_overview.get("monthly_trend", [])
            if len(monthly_trend) >= 2:
                latest = monthly_trend[-1]
                prior = monthly_trend[-2]
                latest_revenue = latest.get("revenue", 0) or 0
                prior_revenue = prior.get("revenue", 0) or 0
                if prior_revenue:
                    mom = ((latest_revenue - prior_revenue) / prior_revenue) * 100
                    key_trends.append(f"Month-over-month revenue {mom:+.1f}%")
                    if mom > 10:
                        opportunities.append("Revenue momentum accelerating")
                    elif mom < -10:
                        risks.append("Revenue declining month-over-month")

            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0
            if net_burn < 0:
                risks.append(f"Negative cash flow: {self._money(net_burn)}")
            elif net_burn > 0:
                opportunities.append("Positive net cash flow")

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0
            if oee_score:
                key_trends.append(f"Manufacturing OEE: {oee_score}%")
                if oee_score < 60:
                    risks.append("Manufacturing OEE below target")
                elif oee_score >= 85:
                    opportunities.append("World-class manufacturing OEE")

            hr = report_data.get("hr", {})
            headcount = hr.get("headcount_metrics", {})
            total_employees = headcount.get("total_employees", 0) or 0
            attrition_rate = (hr.get("attrition_metrics") or {}).get("attrition_rate_pct") or 0
            if total_employees:
                key_trends.append(f"Headcount: {total_employees} employees")
            if attrition_rate > 12:
                risks.append(f"Attrition rate elevated at {attrition_rate:.1f}%")

            if not key_trends:
                key_trends.append("Insufficient historical data for trend analysis")

            return {
                "key_trends": key_trends,
                "emerging_opportunities": opportunities or ["No clear opportunities identified from available data"],
                "risk_factors": risks or ["No significant risks flagged from available data"],
            }
        except Exception as e:
            logger.error(f"Error analyzing weekly trends: {e}")
            return {"key_trends": [], "emerging_opportunities": [], "risk_factors": []}

    def _generate_weekly_recommendations(self, report_data: Dict[str, Any]) -> List[str]:
        """Generate weekly recommendations from real signals in report_data."""
        try:
            recommendations = []

            fin = report_data.get("financial", {})
            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0
            if net_burn < 0:
                recommendations.append(f"Review receivables and payables: negative cash flow {self._money(net_burn)}")

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0
            if oee_score and oee_score < 60:
                recommendations.append(f"Review production efficiency: OEE at {oee_score}%")

            hr = report_data.get("hr", {})
            attrition = hr.get("attrition_metrics", {})
            attrition_rate = attrition.get("attrition_rate_pct", 0) or 0
            attrition_risk = attrition.get("attrition_risk", "low")
            if attrition_rate > 12 or attrition_risk in ("medium", "high"):
                recommendations.append(f"Review HR retention: attrition rate {attrition_rate:.1f}% (risk: {attrition_risk})")

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0
            if revenue_growth < -10:
                recommendations.append("Investigate sales decline and pipeline coverage")

            if not recommendations:
                recommendations.append("Review weekly performance metrics and maintain current operational focus")

            return recommendations
        except Exception as e:
            logger.error(f"Error generating weekly recommendations: {e}")
            return ["Review weekly business performance"]

    def _extract_department_highlights(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract real highlights from each department, or mark data unavailable."""
        try:
            highlights = {}

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue = sales_summary.get("total_revenue", 0)
            highlights["sales"] = f"Period revenue: {self._money(revenue)}" if revenue else "No sales data available"

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0)
            if oee_score:
                highlights["manufacturing"] = f"OEE: {oee_score}% ({oee.get('oee_rating', 'N/A')})"
            else:
                highlights["manufacturing"] = "No manufacturing data available"

            hr = report_data.get("hr", {})
            headcount = hr.get("headcount_metrics", {})
            total_employees = headcount.get("total_employees", 0)
            if total_employees:
                attrition_rate = (hr.get("attrition_metrics") or {}).get("attrition_rate_pct")
                highlights["hr"] = f"Headcount: {total_employees} (attrition {'n/a' if attrition_rate is None else f'{attrition_rate:.1f}%'})"
            else:
                highlights["hr"] = "No HR data available"

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            ytd_profit = fin_overview.get("ytd_profit", 0)
            net_margin = fin_overview.get("net_margin")
            if ytd_profit or net_margin is not None:
                margin_text = f", net margin {net_margin:.1f}%" if net_margin is not None else ""
                highlights["finance"] = f"YTD profit: {self._money(ytd_profit)}{margin_text}"
            else:
                highlights["finance"] = "No financial data available"

            mkt = report_data.get("marketing", {})
            lead_metrics = mkt.get("lead_metrics", {})
            total_leads = lead_metrics.get("total_leads", 0)
            if total_leads:
                conversion = lead_metrics.get("conversion_rate")
                highlights["marketing"] = f"Leads: {total_leads} (conversion {'n/a' if conversion is None else f'{conversion:.1f}%'})"
            else:
                highlights["marketing"] = "No marketing data available"

            return highlights
        except Exception as e:
            logger.error(f"Error extracting department highlights: {e}")
            return {k: "No data available" for k in ["sales", "manufacturing", "hr", "finance", "marketing"]}

    def _review_weekly_goals(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Review progress against weekly goals. Goal tracking is not configured in this system, so report real metrics honestly."""
        try:
            exec_data = report_data.get("executive", {})
            health = exec_data.get("business_health_score") or {}
            score = health.get("overall_score")

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue = sales_summary.get("total_revenue", 0) or 0

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            ytd_revenue = fin_overview.get("ytd_revenue", 0) or 0

            return {
                "goals_on_track": None,
                "goals_behind": None,
                "goals_exceeded": None,
                "overall_progress": "Goal tracking not configured",
                "available_metrics": {
                    "business_health_score": score,
                    "period_revenue": revenue,
                    "ytd_revenue": ytd_revenue,
                },
                "note": "Goal tracking is not yet configured. Use available metrics above for manual review.",
            }
        except Exception as e:
            logger.error(f"Error reviewing weekly goals: {e}")
            return {"goals_on_track": None, "goals_behind": None, "goals_exceeded": None, "overall_progress": "Not configured", "note": "Goal tracking not available"}

    def _health_category(self, score: Optional[float]) -> str:
        if score is None:
            return "no_data"
        if score >= 75:
            return "strong"
        if score >= 50:
            return "moderate"
        return "needs_attention"

    def _assess_monthly_business_health(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Assess monthly business health from real report data."""
        try:
            exec_data = report_data.get("executive", {})
            health = exec_data.get("business_health_score") or {}
            score = health.get("overall_score")

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            net_margin = fin_overview.get("net_margin")
            ytd_profit = fin_overview.get("ytd_profit", 0) or 0

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0

            financial_health = self._health_category(net_margin if net_margin is not None else score)
            operational_health = self._health_category(oee_score) if oee_score else "no_data"
            strategic_health = self._health_category(score)

            return {
                "overall_health": self._health_category(score),
                "financial_health": financial_health,
                "operational_health": operational_health,
                "strategic_health": strategic_health,
                "overall_score": score,
                "net_margin": net_margin,
                "oee_score": oee_score,
                "ytd_profit": ytd_profit,
            }
        except Exception as e:
            logger.error(f"Error assessing monthly business health: {e}")
            return {"overall_health": "unknown", "financial_health": "unknown", "operational_health": "unknown", "strategic_health": "unknown"}

    def _analyze_monthly_financial_performance(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze monthly financial performance from real data."""
        try:
            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            ytd_revenue = fin_overview.get("ytd_revenue", 0) or 0
            ytd_expenses = fin_overview.get("ytd_expenses", 0) or 0
            ytd_profit = fin_overview.get("ytd_profit", 0) or 0
            net_margin = fin_overview.get("net_margin")
            monthly_trend = fin_overview.get("monthly_trend", [])

            revenue_growth = 0
            if len(monthly_trend) >= 2:
                latest = monthly_trend[-1].get("revenue", 0) or 0
                prior = monthly_trend[-2].get("revenue", 0) or 0
                if prior:
                    revenue_growth = ((latest - prior) / prior) * 100

            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0

            def categorize(growth: float, margin: Optional[float]) -> str:
                if growth > 10:
                    return "positive"
                if growth < -10:
                    return "negative"
                return "stable"

            return {
                "revenue_growth": categorize(revenue_growth, net_margin),
                "profitability": "positive" if ytd_profit > 0 else "negative" if ytd_profit < 0 else "break_even",
                "cash_management": "concerning" if net_burn < 0 else "healthy",
                "cost_control": "on_target" if ytd_expenses <= ytd_revenue * 0.85 else "needs_attention",
                "ytd_revenue": ytd_revenue,
                "ytd_profit": ytd_profit,
                "net_margin": net_margin,
                "month_over_month_revenue_growth": round(revenue_growth, 2),
                "net_burn_rate": net_burn,
            }
        except Exception as e:
            logger.error(f"Error analyzing monthly financial performance: {e}")
            return {"revenue_growth": "stable", "profitability": "stable", "cash_management": "stable", "cost_control": "stable"}

    def _analyze_monthly_operations(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze monthly operational performance from real manufacturing data."""
        try:
            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0
            prod = mfg.get("production_metrics", {})
            completion_rate = prod.get("completion_rate_pct", 0) or 0
            prod_growth = prod.get("monthly_growth_rate", 0) or 0
            quality = mfg.get("quality_metrics", {})
            on_time = quality.get("on_time_completion_pct", 0) or 0

            def efficiency_cat(score: float, growth: float) -> str:
                if score >= 85 and growth >= 0:
                    return "improving"
                if score >= 60:
                    return "stable"
                return "needs_improvement"

            return {
                "efficiency_metrics": efficiency_cat(oee_score, prod_growth),
                "quality_metrics": "stable" if on_time >= 80 else "needs_improvement" if on_time else "no_data",
                "capacity_utilization": "optimal" if completion_rate >= 80 else "underutilized" if completion_rate else "no_data",
                "innovation_progress": "on_track" if prod_growth >= 0 else "declining",
                "oee_score": oee_score,
                "completion_rate_pct": completion_rate,
                "production_growth_rate": prod_growth,
                "on_time_completion_pct": on_time,
            }
        except Exception as e:
            logger.error(f"Error analyzing monthly operations: {e}")
            return {"efficiency_metrics": "no_data", "quality_metrics": "no_data", "capacity_utilization": "no_data", "innovation_progress": "no_data"}

    def _review_strategic_initiatives(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Review strategic initiatives progress. Initiative tracking is not configured; report honestly."""
        try:
            exec_data = report_data.get("executive", {})
            health = exec_data.get("business_health_score") or {}
            score = health.get("overall_score")

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0

            return {
                "initiatives_completed": None,
                "initiatives_in_progress": None,
                "initiatives_delayed": None,
                "overall_progress": "Strategic initiative tracking not configured",
                "available_indicators": {
                    "business_health_score": score,
                    "revenue_growth_rate": revenue_growth,
                    "oee_score": oee_score,
                },
                "note": "Strategic initiative tracking is not yet configured. Use the indicators above as proxies.",
            }
        except Exception as e:
            logger.error(f"Error reviewing strategic initiatives: {e}")
            return {"initiatives_completed": None, "initiatives_in_progress": None, "initiatives_delayed": None, "overall_progress": "Not configured", "note": "Strategic tracking not available"}

    def _analyze_market_position(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze market position. No external market/competitive data source exists; report internal concentration only."""
        try:
            sales = report_data.get("sales", {})
            dimensions = sales.get("dimensions", {})
            by_territory = dimensions.get("by_territory", [])
            by_segment = dimensions.get("by_customer_segment", [])

            def concentration(rows: List[Dict[str, Any]], key: str = "revenue") -> Dict[str, Any]:
                if not rows:
                    return {"top_share_pct": None, "top_item": None}
                total = sum(float(r.get(key, 0) or 0) for r in rows)
                if not total:
                    return {"top_share_pct": None, "top_item": None}
                top = max(rows, key=lambda r: float(r.get(key, 0) or 0))
                top_value = float(top.get(key, 0) or 0)
                return {
                    "top_share_pct": round((top_value / total) * 100, 1),
                    "top_item": top.get("territory") or top.get("segment") or top.get("customer_group") or "Unknown",
                }

            territory_concentration = concentration(by_territory, "revenue")
            segment_concentration = concentration(by_segment, "revenue")

            return {
                "market_share": "not_available",
                "competitive_position": "not_available",
                "market_trends": "not_available",
                "growth_opportunities": "identified" if territory_concentration.get("top_share_pct", 100) and territory_concentration["top_share_pct"] < 50 else "concentrated",
                "internal_concentration": {
                    "territory": territory_concentration,
                    "customer_segment": segment_concentration,
                },
                "note": "External market share and competitor data are not available. Internal concentration metrics are shown instead.",
            }
        except Exception as e:
            logger.error(f"Error analyzing market position: {e}")
            return {"market_share": "not_available", "competitive_position": "not_available", "market_trends": "not_available", "growth_opportunities": "unknown", "note": "Market data unavailable"}

    def _assess_monthly_risks(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Assess monthly risk factors from real signals in report_data."""
        try:
            fin = report_data.get("financial", {})
            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0
            fin_overview = fin.get("overview", {})
            ytd_profit = fin_overview.get("ytd_profit", 0) or 0

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0
            prod = mfg.get("production_metrics", {})
            completion_rate = prod.get("completion_rate_pct", 0) or 0

            hr = report_data.get("hr", {})
            attrition = hr.get("attrition_metrics", {})
            attrition_rate = attrition.get("attrition_rate_pct", 0) or 0
            attrition_risk = attrition.get("attrition_risk", "low")

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0

            def risk_level(value: float, high: float, medium: float) -> str:
                if value >= high or value < 0:
                    return "high" if value < 0 else "medium"
                if value >= medium:
                    return "medium"
                return "low"

            financial_risk = "high" if net_burn < 0 or ytd_profit < 0 else "low"
            operational_risk = "high" if (oee_score and oee_score < 60) or (completion_rate and completion_rate < 60) else "medium" if (oee_score and oee_score < 80) else "low"
            people_risk = "high" if attrition_rate > 20 or attrition_risk == "high" else "medium" if attrition_rate > 12 or attrition_risk == "medium" else "low"
            market_risk = "high" if revenue_growth < -10 else "medium" if revenue_growth < 0 else "low"

            return {
                "financial_risks": financial_risk,
                "operational_risks": operational_risk,
                "market_risks": market_risk,
                "strategic_risks": people_risk,
                "net_burn_rate": net_burn,
                "ytd_profit": ytd_profit,
                "attrition_rate_pct": attrition_rate,
                "revenue_growth_rate": revenue_growth,
            }
        except Exception as e:
            logger.error(f"Error assessing monthly risks: {e}")
            return {"financial_risks": "low", "operational_risks": "low", "market_risks": "low", "strategic_risks": "low"}

    def _generate_forward_outlook(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate forward-looking outlook from real trends."""
        try:
            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0

            mfg = report_data.get("manufacturing", {})
            prod = mfg.get("production_metrics", {})
            prod_growth = prod.get("monthly_growth_rate", 0) or 0

            fin = report_data.get("financial", {})
            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0

            if revenue_growth > 10 and prod_growth >= 0 and net_burn >= 0:
                outlook = "positive"
            elif revenue_growth < -10 or net_burn < 0:
                outlook = "caution"
            else:
                outlook = "stable"

            priorities = []
            if net_burn < 0:
                priorities.append("Improve cash flow: review receivables and payables")
            if revenue_growth < 0:
                priorities.append("Stabilize revenue: review pipeline and sales coverage")
            if prod_growth < 0:
                priorities.append("Improve production momentum")
            if not priorities:
                priorities.append("Maintain operational momentum")
                priorities.append("Monitor key risk indicators")

            return {
                "next_month_outlook": outlook,
                "quarterly_forecast": outlook,
                "key_priorities": priorities,
                "revenue_growth_rate": revenue_growth,
                "production_growth_rate": prod_growth,
                "net_burn_rate": net_burn,
            }
        except Exception as e:
            logger.error(f"Error generating forward outlook: {e}")
            return {"next_month_outlook": "stable", "quarterly_forecast": "stable", "key_priorities": ["Maintain business performance"]}

    def _generate_board_summary(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate board-ready summary from real achievements and challenges."""
        try:
            exec_data = report_data.get("executive", {})
            health = exec_data.get("business_health_score") or {}
            score = health.get("overall_score")

            fin = report_data.get("financial", {})
            fin_overview = fin.get("overview", {})
            ytd_profit = fin_overview.get("ytd_profit", 0) or 0
            net_margin = fin_overview.get("net_margin")
            cash_flow = fin.get("cash_flow", {})
            net_burn = -(cash_flow.get("net_burn_rate") or 0) or 0

            mfg = report_data.get("manufacturing", {})
            oee = mfg.get("oee_analysis", {})
            oee_score = oee.get("oee_score_pct", 0) or 0

            sales = report_data.get("sales", {})
            sales_summary = sales.get("summary", {}) or sales.get("revenue_metrics", {})
            revenue = sales_summary.get("total_revenue", 0) or 0
            revenue_growth = sales_summary.get("revenue_growth_rate", 0) or 0

            achievements = []
            challenges = []
            recommendations = []

            if score is not None and score >= 75:
                achievements.append(f"Strong business health score: {score}/100")
            if ytd_profit > 0:
                achievements.append(f"YTD profit: {self._money(ytd_profit)}")
            if net_margin is not None and net_margin >= 15:
                achievements.append(f"Healthy net margin: {net_margin:.1f}%")
            if oee_score >= 85:
                achievements.append(f"World-class manufacturing OEE: {oee_score}%")
            if revenue > 0 and revenue_growth > 0:
                achievements.append(f"Revenue growth: {revenue_growth:.1f}%")
            if net_burn >= 0:
                achievements.append("Positive net cash flow")

            if score is not None and score < 50:
                challenges.append(f"Business health score low: {score}/100")
            if net_burn < 0:
                challenges.append(f"Negative cash flow: {self._money(net_burn)}")
            if oee_score and oee_score < 60:
                challenges.append(f"Low OEE: {oee_score}%")
            if revenue_growth < -10:
                challenges.append(f"Revenue declining: {revenue_growth:.1f}%")

            if not achievements:
                achievements.append("Business operations continuing")
            if not challenges:
                challenges.append("No major challenges flagged from available data")

            if net_burn < 0:
                recommendations.append("Approve cash-flow improvement plan")
            if revenue_growth < -10:
                recommendations.append("Review sales strategy and pipeline coverage")
            if not recommendations:
                recommendations.append("Continue monitoring key performance indicators")
                recommendations.append("Review quarterly targets against actuals")

            executive_summary = f"Business health {score}/100" if score is not None else frappe._("Business health not available")
            if revenue:
                executive_summary += f" | Revenue: {self._money(revenue)}"
            if ytd_profit:
                executive_summary += f" | YTD profit: {self._money(ytd_profit)}"
            if net_burn < 0:
                executive_summary += f" | Negative cash flow: {self._money(net_burn)}"

            return {
                "executive_summary": executive_summary,
                "key_achievements": achievements,
                "key_challenges": challenges,
                "board_recommendations": recommendations,
            }
        except Exception as e:
            logger.error(f"Error generating board summary: {e}")
            return {"executive_summary": "Monthly business performance review", "key_achievements": [], "key_challenges": [], "board_recommendations": ["Review monthly performance metrics"]}
    
    def _generate_pdf_report(self, report_content: Dict[str, Any], report_type: str) -> str:
        """Generate PDF report from content"""
        try:
            html_template = self._get_report_template(report_type)
            
            template = Template(html_template)
            html_content = template.render(**report_content)
            
            pdf_content = HTML(string=html_content).write_pdf()
            
            report_name = f"executive_report_{report_type}_{report_content['report_date']}"
            # Owner-only temp file (mkstemp is 0600) in the private site folder; it is
            # attached to the Executive Report and deleted by `_save_report_record`.
            fd, pdf_path = tempfile.mkstemp(
                prefix=f"{report_name}_", suffix=".pdf", dir=frappe.get_site_path("private")
            )
            with os.fdopen(fd, "wb") as f:
                f.write(pdf_content)

            return pdf_path
            
        except Exception as e:
            logger.error(f"Error generating PDF report: {e}")
            return ""
    
    def _get_report_template(self, report_type: str) -> str:
        """Get HTML template for report type"""
        if report_type == "daily":
            return self._get_daily_report_template()
        elif report_type == "weekly":
            return self._get_weekly_report_template()
        else:  # monthly
            return self._get_monthly_report_template()
    
    def _get_daily_report_template(self) -> str:
        """Get daily report HTML template"""
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>{{ report_type }}</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .header { text-align: center; margin-bottom: 30px; border-bottom: 2px solid #333; padding-bottom: 20px; }
                .section { margin-bottom: 25px; }
                .section h2 { color: #2c3e50; border-left: 4px solid #3498db; padding-left: 10px; }
                .metric { display: inline-block; margin: 10px; padding: 15px; border: 1px solid #ddd; border-radius: 5px; }
                .alert { background-color: #f8d7da; border: 1px solid #f5c6cb; padding: 10px; margin: 5px 0; border-radius: 4px; }
                .highlight { background-color: #d4edda; border: 1px solid #c3e6cb; padding: 10px; margin: 5px 0; border-radius: 4px; }
                .footer { margin-top: 40px; text-align: center; font-size: 12px; color: #666; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>{{ report_type }}</h1>
                <p>{{ period_covered }} | Generated: {{ generated_at.strftime('%B %d, %Y at %I:%M %p') }}</p>
            </div>
            
            <div class="section">
                <h2>Executive Summary</h2>
                <p>{{ executive_summary }}</p>
            </div>
            
            <div class="section">
                <h2>Key Metrics</h2>
                {% for metric, value in key_metrics.items() %}
                    <div class="metric">
                        <strong>{{ metric.replace('_', ' ').title() }}:</strong> {{ value if value is not none else '-' }}
                        {% if (key_metrics_target or {}).get(metric) is not none %}<br>Target: {{ key_metrics_target[metric] }}{% endif %}
                        {% if (key_metrics_py or {}).get(metric) is not none %}<br>Prior year: {{ key_metrics_py[metric] }}{% endif %}
                    </div>
                {% endfor %}
            </div>
            
            {% if alerts %}
            <div class="section">
                <h2>Alerts & Exceptions</h2>
                {% for alert in alerts %}
                    <div class="alert">
                        <strong>{{ alert.type }} ({{ alert.priority.upper() }}):</strong> {{ alert.message }}
                        <br><em>Action Required:</em> {{ alert.action_required }}
                    </div>
                {% endfor %}
            </div>
            {% endif %}
            
            <div class="section">
                <h2>Action Items</h2>
                <ul>
                {% for item in action_items %}
                    <li>{{ item }}</li>
                {% endfor %}
                </ul>
            </div>
            
            <div class="section">
                <h2>Performance Highlights</h2>
                {% for highlight in performance_highlights %}
                    <div class="highlight">{{ highlight }}</div>
                {% endfor %}
            </div>
            
            <div class="footer">
                <p>This report was automatically generated by Nakhoda Intelligence</p>
            </div>
        </body>
        </html>
        """
    
    def _get_weekly_report_template(self) -> str:
        """Get weekly report HTML template"""
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>{{ report_type }}</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .header { text-align: center; margin-bottom: 30px; border-bottom: 2px solid #333; padding-bottom: 20px; }
                .section { margin-bottom: 25px; page-break-inside: avoid; }
                .section h2 { color: #2c3e50; border-left: 4px solid #3498db; padding-left: 10px; }
                .trend-positive { color: #27ae60; }
                .trend-negative { color: #e74c3c; }
                .recommendation { background-color: #e8f4f8; border-left: 4px solid #3498db; padding: 10px; margin: 5px 0; }
                .footer { margin-top: 40px; text-align: center; font-size: 12px; color: #666; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>{{ report_type }}</h1>
                <p>{{ period_covered }} | Generated: {{ generated_at.strftime('%B %d, %Y at %I:%M %p') }}</p>
            </div>
            
            <div class="section">
                <h2>Executive Summary</h2>
                <p>{{ executive_summary }}</p>
            </div>
            
            <div class="section">
                <h2>Weekly Performance Analysis</h2>
                <p><strong>Revenue Trend:</strong> {{ weekly_performance.revenue_trend }}</p>
                <p><strong>Efficiency Trend:</strong> {{ weekly_performance.efficiency_trend }}</p>
                <p><strong>Cost Management:</strong> {{ weekly_performance.cost_trend }}</p>
                <p><strong>Overall Assessment:</strong> {{ weekly_performance.overall_assessment }}</p>
            </div>
            
            <div class="section">
                <h2>Strategic Recommendations</h2>
                {% for rec in strategic_recommendations %}
                    <div class="recommendation">{{ rec }}</div>
                {% endfor %}
            </div>
            
            <div class="footer">
                <p>Weekly Executive Report - Nakhoda Intelligence</p>
            </div>
        </body>
        </html>
        """
    
    def _get_monthly_report_template(self) -> str:
        """Get monthly report HTML template"""
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>{{ report_type }}</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }
                .header { text-align: center; margin-bottom: 30px; border-bottom: 2px solid #333; padding-bottom: 20px; }
                .section { margin-bottom: 30px; page-break-inside: avoid; }
                .section h2 { color: #2c3e50; border-left: 4px solid #3498db; padding-left: 10px; }
                .board-summary { background-color: #f8f9fa; border: 2px solid #dee2e6; padding: 20px; margin: 20px 0; }
                .achievement { color: #27ae60; margin: 5px 0; }
                .challenge { color: #e74c3c; margin: 5px 0; }
                .footer { margin-top: 40px; text-align: center; font-size: 12px; color: #666; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>{{ report_type }}</h1>
                <p>{{ period_covered }} | Generated: {{ generated_at.strftime('%B %d, %Y at %I:%M %p') }}</p>
            </div>
            
            <div class="section">
                <h2>Executive Summary</h2>
                <p>{{ executive_summary }}</p>
            </div>
            
            <div class="section board-summary">
                <h2>Board Summary</h2>
                <p><strong>Executive Summary:</strong> {{ board_summary.executive_summary }}</p>
                <h3>Key Achievements:</h3>
                <ul>
                {% for achievement in board_summary.key_achievements %}
                    <li class="achievement">{{ achievement }}</li>
                {% endfor %}
                </ul>
                <h3>Key Challenges:</h3>
                <ul>
                {% for challenge in board_summary.key_challenges %}
                    <li class="challenge">{{ challenge }}</li>
                {% endfor %}
                </ul>
                <h3>Board Recommendations:</h3>
                <ul>
                {% for rec in board_summary.board_recommendations %}
                    <li>{{ rec }}</li>
                {% endfor %}
                </ul>
            </div>
            
            <div class="section">
                <h2>Business Health Assessment</h2>
                <p><strong>Overall Health:</strong> {{ business_health.overall_health }}</p>
                <p><strong>Financial Health:</strong> {{ business_health.financial_health }}</p>
                <p><strong>Operational Health:</strong> {{ business_health.operational_health }}</p>
                <p><strong>Strategic Health:</strong> {{ business_health.strategic_health }}</p>
            </div>
            
            <div class="section">
                <h2>Forward Outlook</h2>
                <p><strong>Next Month Outlook:</strong> {{ forward_outlook.next_month_outlook }}</p>
                <p><strong>Quarterly Forecast:</strong> {{ forward_outlook.quarterly_forecast }}</p>
                <h3>Key Priorities:</h3>
                <ul>
                {% for priority in forward_outlook.key_priorities %}
                    <li>{{ priority }}</li>
                {% endfor %}
                </ul>
            </div>
            
            <div class="footer">
                <p>Monthly Executive Report - Comprehensive Business Intelligence Analysis</p>
            </div>
        </body>
        </html>
        """
    
    def _save_report_record(self, report_content: Dict[str, Any], pdf_path: str, report_type: str):
        """Save report record to database.

        Creates an `Executive Report` doc holding the full report content
        (so preview/list never need to re-run the ML pipeline) and attaches
        the PDF to it via the standard file-manager, which creates the File
        record with a valid `attached_to_doctype`/`attached_to_name` and
        needs no pre-existing folder -- the earlier version pointed at a
        `Home/Executive Reports` folder and an `Executive Report` doctype
        that did not exist, so every report failed to save.
        """
        try:
            import json
            report_doc = frappe.get_doc({
                "doctype": "Executive Report",
                "report_type": report_type,
                "report_date": report_content["report_date"],
                "period_covered": report_content.get("period_covered", ""),
                "generated_at": report_content.get("generated_at") or now_datetime(),
                # `report_content` carries real `datetime`/`date` objects
                # (`generated_at`, `report_date`, and any date inside
                # `detailed_data`) that plain `json.dumps` cannot serialize.
                # Pre-serializing with `default=str` here, rather than letting
                # the JSON fieldtype's own `json.dumps(value)` run on the raw
                # dict, is what actually failed on every prior save attempt.
                "report_data": json.dumps(report_content, default=str),
                "status": "Generated",
            })
            report_doc.insert(ignore_permissions=True)

            if pdf_path:
                from frappe.utils.file_manager import save_file
                with open(pdf_path, "rb") as f:
                    pdf_bytes = f.read()
                file_doc = save_file(
                    fname=f"executive_report_{report_type}_{report_content['report_date']}.pdf",
                    content=pdf_bytes,
                    dt="Executive Report",
                    dn=report_doc.name,
                    is_private=1,
                )
                report_doc.pdf_file = file_doc.file_url
                report_doc.save(ignore_permissions=True)

            return report_doc

        except Exception as e:
            logger.error(f"Error saving report record: {e}")
            return None
        finally:
            if pdf_path and os.path.exists(pdf_path):
                os.unlink(pdf_path)
    
    def send_report_via_email(self, pdf_file_url: str, recipients: List[str], report_type: str, report_date: str):
        """Mail the stored report PDF (an attachment of the Executive Report) to recipients"""
        subject = f"Executive Report - {report_type.title()} | {report_date}"

        message = f"""
        Dear Executive Team,

        Please find attached the {report_type} executive report for {report_date}.

        This report provides a comprehensive overview of business performance and includes:
        - Key performance metrics
        - Business health assessment
        - Strategic recommendations
        - Action items requiring attention

        The report has been generated by Nakhoda Intelligence.

        Best regards,
        Business Intelligence Team
        """
        pdf = frappe.get_doc(
            "File", {"file_url": pdf_file_url, "attached_to_doctype": "Executive Report"}
        ).get_content()

        frappe.sendmail(
            recipients=recipients,
            subject=subject,
            message=message,
            attachments=[{
                "fname": f"executive_report_{report_type}_{report_date}.pdf",
                "fcontent": pdf,
            }]
        )

        logger.info(f"Executive report sent to {len(recipients)} recipients")


def executive_report_recipients() -> List[str]:
    """Addresses from `Nakhoda Intelligence Settings` (`executive_report_recipients`), the only source."""
    raw = frappe.db.get_single_value("Nakhoda Intelligence Settings", "executive_report_recipients") or ""
    return [r for r in validate_email_address(raw.replace("\n", ","), throw=False).split(",") if r]


def send_executive_report_email(report_type: str = "daily"):
    """Generate the report as the caller and mail it to the configured recipients.

    Recipients come only from `Nakhoda Intelligence Settings`
    (`executive_report_recipients`); the caller never supplies them, so this cannot
    be used to mail company figures to an arbitrary address.
    """
    try:
        recipients = executive_report_recipients()
        if not recipients:
            return {"error": "No executive report recipients are set in Nakhoda Intelligence Settings"}

        reports_system = ExecutiveReports()

        if report_type == "daily":
            result = reports_system.generate_daily_executive_report()
        elif report_type == "weekly":
            result = reports_system.generate_weekly_executive_report()
        elif report_type == "monthly":
            result = reports_system.generate_monthly_executive_report()
        else:
            return {"error": "Invalid report type"}

        if not (result.get("success") and result.get("report_path")):
            return {"error": "Failed to generate report"}

        reports_system.send_report_via_email(
            result["report_path"],
            recipients,
            report_type,
            str(result["report_data"]["report_date"])
        )
        return {
            "success": True,
            "message": f"Executive report sent to {len(recipients)} recipients",
        }

    except Exception as e:
        frappe.log_error(f"Executive report email API error: {e}")
        return {"error": str(e)}