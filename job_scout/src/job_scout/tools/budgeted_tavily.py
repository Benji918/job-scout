"""Budget-capped Tavily search tool.

Wraps TavilySearchTool with a session-level call counter so the crew can
never burn through the free-tier quota in a single run.

Default cap: 25 searches per run (middle of the 20-30 safe range).
Override via env var: TAVILY_MAX_SEARCHES=<int>
"""

from __future__ import annotations

import os
from typing import ClassVar, Type

from crewai.tools import BaseTool
from crewai_tools import TavilySearchTool
from pydantic import BaseModel, Field


class TavilySearchInput(BaseModel):
    query: str = Field(..., description="The search query to execute.")


class BudgetedTavilySearchTool(BaseTool):
    """TavilySearchTool with a hard per-run search budget.

    When the budget is exhausted it returns a BUDGET_EXHAUSTED signal
    instead of making another API call, so the agent stops gracefully
    rather than looping until an API error.
    """

    name: str = "TavilySearch"
    description: str = (
        "AI-powered web search using Tavily. Returns relevant web results "
        "and content snippets for a given query. Budgeted to prevent quota "
        "exhaustion on free-tier plans."
    )
    args_schema: Type[BaseModel] = TavilySearchInput

    # Shared session counter — reset between process restarts
    _call_count: ClassVar[int] = 0

    @classmethod
    def _get_cap(cls) -> int:
        try:
            return int(os.getenv("TAVILY_MAX_SEARCHES", "25"))
        except ValueError:
            return 25

    @classmethod
    def reset_budget(cls) -> None:
        """Call this between crew runs if running multiple crews in-process."""
        cls._call_count = 0

    def _run(self, query: str) -> str:
        cap = self._get_cap()

        if BudgetedTavilySearchTool._call_count >= cap:
            return (
                f"[BUDGET_EXHAUSTED: Tavily search budget of {cap} calls has been "
                f"reached for this run. Do NOT retry. Stop searching and compile "
                f"your results from what you have already gathered.]"
            )

        BudgetedTavilySearchTool._call_count += 1
        remaining = cap - BudgetedTavilySearchTool._call_count
        print(
            f"[TavilySearch] call {BudgetedTavilySearchTool._call_count}/{cap} "
            f"({remaining} remaining) — query: {query!r}"
        )

        # Delegate to the real Tavily tool and cap result size
        tool = TavilySearchTool()
        result = tool.run(query)
        # Cap to ~1 500 chars (~375 tokens) so tool output stays within context budget
        if isinstance(result, str) and len(result) > 1500:
            result = result[:1500] + "\n... [TRUNCATED FOR TOKEN BUDGET]"
        return result
