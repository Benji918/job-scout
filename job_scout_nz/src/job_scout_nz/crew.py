import os
import sys
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.knowledge.source.text_file_knowledge_source import TextFileKnowledgeSource
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.events.event_bus import crewai_event_bus
from crewai.events.types.llm_events import LLMCallFailedEvent
from crewai.events.types.tool_usage_events import ToolUsageErrorEvent
from crewai_tools import SerperDevTool, FirecrawlSearchTool, EXASearchTool
from job_scout_nz.tools.safe_scraper import SafeJobScrapeTool


# Fail-fast listener: halts execution immediately on critical quota/auth errors
_QUOTA_ERROR_PATTERNS = [
    "insufficient_quota",
    "credit_balance_exhausted",
    "you have no credits remaining",
    "error code: 429",
    "exceeded your current quota",
    "billing",
    "invalid_api_key",
    "incorrect api key",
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
    """Get available tools for job_scout_nz based on configured API keys.

    Each search tool is only loaded when its API key is set, and page scraping
    uses SafeJobScrapeTool to prevent bot-wall looping and token bloat.
    """
    tools = []

    if os.getenv("SERPER_API_KEY"):
        tools.append(SerperDevTool())

    if os.getenv("EXA_API_KEY"):
        tools.append(EXASearchTool())

    if os.getenv("FIRECRAWL_API_KEY"):
        tools.append(FirecrawlSearchTool())

    # Token-efficient, bot-wall-safe scraper
    tools.append(SafeJobScrapeTool())

    if not tools:
        raise RuntimeError(
            "No job-scout tools could be created: set at least one of "
            "SERPER_API_KEY or EXA_API_KEY in .env"
        )
    return tools


@CrewBase
class JobScoutNZ():
    """JobScout NZ crew for New Zealand accredited-employer / visa-sponsored roles"""

    agents: list[BaseAgent]
    tasks: list[Task]

    @agent
    def search_orchestrator(self) -> Agent:
        return Agent(
            config=self.agents_config['search_orchestrator'], # type: ignore[index]
            inject_date=True,
            max_iter=5,
            max_retry_limit=0,
            verbose=True
        )

    @agent
    def cv_strategist(self) -> Agent:
        return Agent(
            config=self.agents_config['cv_strategist'], # type: ignore[index]
            inject_date=True,
            max_iter=5,
            max_retry_limit=0,
            verbose=True
        )

    @agent
    def job_scout(self) -> Agent:
        return Agent(
            config=self.agents_config['job_scout'], # type: ignore[index]
            tools=get_job_scout_tools(),
            inject_date=True,
            max_iter=10,             # Hard cap on iterations to prevent runaway loops
            max_execution_time=300,  # 5-minute cap
            max_rpm=20,              # Protect against API rate limits
            max_retry_limit=0,       # Zero retries on fatal tool/LLM errors
            verbose=True
        )

    @agent
    def opportunity_reviewer(self) -> Agent:
        return Agent(
            config=self.agents_config['opportunity_reviewer'], # type: ignore[index]
            inject_date=True,
            max_iter=5,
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
        """Creates the JobScout NZ crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
            planning=False,       # Disabled to avoid redundant planning LLM calls
            skills=["./skills"],  # Methodological guidance for agents
            knowledge_sources=[
                TextFileKnowledgeSource(file_paths=["user_resume.txt"])
            ],
            memory=False,         # Disabled to prevent high OpenAI embedding costs on every turn
        )
