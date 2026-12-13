"""Pricing and Machine Learning chat agents.

Both pages used to share the General agent, whose snapshot could only show one of them. Each
now has its own, so `dashboard_snapshot` and the persona match the page being looked at.
"""

from typing import Optional

from nakhoda.intelligence.agents.general_agent import GeneralIntelligenceAgent
from nakhoda.intelligence.agents.registry import AgentRegistry


class _PageAgent(GeneralIntelligenceAgent):
    focus = ""

    def _get_default_system_prompt(self, context: Optional[dict] = None) -> str:
        return super()._get_default_system_prompt(context) + f"\n\n## Your page\n{self.focus}"


@AgentRegistry.register("Pricing")
class PricingIntelligenceAgent(_PageAgent):
    dashboard_type = "Pricing"
    agent_name = "Pricing Intelligence Agent"
    description = "AI assistant for realised selling prices, margins by item and discount pressure"
    focus = (
        "You answer about the Pricing dashboard: margin by item against the cost booked on the invoice line, discount "
        "pressure against list price, price trends and items sold below cost."
    )


@AgentRegistry.register("ML")
class MLIntelligenceAgent(_PageAgent):
    dashboard_type = "ML"
    agent_name = "ML Intelligence Agent"
    description = "AI assistant for the state of the models the app trains and the data behind them"
    focus = (
        "You answer about the Machine Learning dashboard: which models are trained, the method "
        "each uses, the rows behind it, its quality, and the libraries and tables it depends on."
    )
