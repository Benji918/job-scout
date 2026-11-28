import os
import sys
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.events.event_bus import crewai_event_bus
from crewai.events.types.llm_events import LLMCallFailedEvent
from crewai.events.types.tool_usage_events import ToolUsageErrorEvent
from crewai import LLM
from job_scout.tools.budgeted_tavily import BudgetedTavilySearchTool
from job_scout.tools.safe_scraper import SafeJobScrapeTool

# Groq LLM via its OpenAI-compatible endpoint
groq_llm = LLM(
    model="groq/qwen/qwen3.8-27b",
    api_key=os.getenv("GROQ_API_KEY"),
    temperature=0.5,
    max_tokens=768,  # Cap output to stay within the 8000 TPM free-tier budget
    # Let LiteLLM back off and retry transient TPM limits instead of failing.
    additional_params={"num_retries": 6},
)

# Fail-fast listener: halts execution immediately on critical quota/auth errors.
# Transient TPM/RPM rate limits are deliberately NOT here: LiteLLM retries
# those (num_retries above) because waiting is the correct response.
_QUOTA_ERROR_PATTERNS = [
    "insufficient_quota",
    "credit_balance_exhausted",
    "you have no credits remaining",
    "exceeded your current quota",
    "invalid_api_key",
    "incorrect api key",
    "tokens per day",
    "tpd",
]


@crewai_event_bus.on(LLMCallFailedEvent)
def on_llm_call_failed(_source, event: LLMCallFailedEvent):
    error_str = str(getattr(event, "error", "")).lower()
    if any(pat in error_str for pat in _QUOTA_ERROR_PATTERNS):
        print(
            f"\n\n[FATAL QUOTA/AUTH ERROR] LLM call failed: {event.error}\n"
            f"Stopping crew execution immediately to prevent looping.\n",
            file=sys.stderr,
        )
        sys.exit(1)


@crewai_event_bus.on(ToolUsageErrorEvent)
def on_tool_usage_error(_source, event: ToolUsageErrorEvent):
    error_str = str(getattr(event, "error", "")).lower()
    if any(pat in error_str for pat in _QUOTA_ERROR_PATTERNS):
        print(
            f"\n\n[FATAL QUOTA/AUTH ERROR] Tool '{event.tool_name}' failed: {event.error}\n"
            f"Stopping crew execution immediately to prevent looping.\n",
            file=sys.stderr,
        )
        sys.exit(1)


def get_job_scout_tools():
    """Get available tools for job_scout based on configured API keys.

    Tavily handles web search and extraction; SafeJobScrapeTool provides
    token-efficient, bot-wall-safe direct scraping of job posting pages.
    """
    if not os.getenv("TAVILY_API_KEY"):
        raise RuntimeError(
            "No job-scout tools could be created: set TAVILY_API_KEY in .env"
        )

    return [
        BudgetedTavilySearchTool(),   # AI-powered web search & extraction via Tavily (budgeted)
        SafeJobScrapeTool(),  # Token-efficient, bot-wall-safe direct scraper
    ]


@CrewBase
class JobScout():
    """JobScout crew"""

    agents: list[BaseAgent]
    tasks: list[Task]

    @agent
    def search_orchestrator(self) -> Agent:
        return Agent(
            config=self.agents_config['search_orchestrator'], # type: ignore[index]
            llm=groq_llm,
            inject_date=True,
            max_iter=2,
            max_rpm=2,
            max_retry_limit=0,
            verbose=True
        )

    @agent
    def cv_strategist(self) -> Agent:
        return Agent(
            config=self.agents_config['cv_strategist'], # type: ignore[index]
            llm=groq_llm,
            inject_date=True,
            max_iter=2,
            max_rpm=2,
            max_retry_limit=0,
            verbose=True
        )

    @agent
    def job_scout(self) -> Agent:
        return Agent(
            config=self.agents_config['job_scout'], # type: ignore[index]
            llm=groq_llm,
            tools=get_job_scout_tools(),
            inject_date=True,
            max_iter=5,              # 3-5 queries + 2-3 scrapes, no runaway loops
            max_execution_time=300,  # 5-minute cap
            max_rpm=6,               # Space calls out to stay inside TPM windows
            max_retry_limit=0,       # Zero retries on fatal tool/LLM errors
            verbose=True
        )

    @agent
    def opportunity_reviewer(self) -> Agent:
        return Agent(
            config=self.agents_config['opportunity_reviewer'], # type: ignore[index]
            llm=groq_llm,
            inject_date=True,
            max_iter=2,
            max_rpm=2,
            max_retry_limit=0,
            verbose=True
        )

    @task
    def analyze_profile_task(self) -> Task:
        return Task(
            config=self.tasks_config['analyze_profile_task'], # type: ignore[index]
        )

    @task
    def scout_jobs_task(self) -> Task:
        return Task(
            config=self.tasks_config['scout_jobs_task'], # type: ignore[index]
        )

    @task
    def review_opportunities_task(self) -> Task:
        return Task(
            config=self.tasks_config['review_opportunities_task'], # type: ignore[index]
        )

    @task
    def orchestrate_search_task(self) -> Task:
        return Task(
            config=self.tasks_config['orchestrate_search_task'], # type: ignore[index]
            output_file='report.md'
        )

    @crew
    def crew(self) -> Crew:
        """Creates the JobScout crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
            planning=False,       # Disabled to avoid redundant planning LLM calls
            skills=["./skills"],  # Methodological guidance for agents
            memory=False,         # Disabled to prevent embedding costs on every turn
        )
