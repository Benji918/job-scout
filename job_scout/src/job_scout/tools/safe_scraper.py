"""Safe, token-efficient, bot-wall-aware web scraper for job postings."""

from __future__ import annotations

import re
import sys
from typing import ClassVar, Set, Type
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from crewai.tools import BaseTool
from pydantic import BaseModel, Field


class SafeJobScrapeInput(BaseModel):
    website_url: str = Field(
        ..., description="The direct URL of the job posting or career page to scrape."
    )


class SafeJobScrapeTool(BaseTool):
    name: str = "SafeJobScraper"
    description: str = (
        "Safely scrapes the text of a job posting URL. Extracts relevant job description "
        "content while automatically filtering out page boilerplate and navigation. Detects bot-walls "
        "(Cloudflare, 403, captcha) and skips them immediately without hanging or retrying."
    )
    args_schema: Type[BaseModel] = SafeJobScrapeInput

    # Shared domain blocklist and URL cache for the current session
    _blocked_domains: ClassVar[Set[str]] = set()
    _seen_urls: ClassVar[Set[str]] = set()

    # Domains known to aggressively block headless/scripted scraping
    _known_botwall_domains: ClassVar[Set[str]] = {
        "linkedin.com",
        "www.linkedin.com",
        "indeed.com",
        "www.indeed.com",
        "nz.indeed.com",
        "glassdoor.com",
        "www.glassdoor.com",
    }

    def _run(self, website_url: str) -> str:
        website_url = (website_url or "").strip()
        if not website_url:
            return "Error: No URL provided."

        parsed_url = urlparse(website_url)
        domain = parsed_url.netloc.lower()

        # Check known bot-wall aggregators
        if any(bad in domain for bad in self._known_botwall_domains):
            return (
                f"[SKIPPED: {domain} is protected by strict anti-bot mechanisms. "
                f"Do not scrape directly; rely on search snippet data instead.]"
            )

        # Check if domain was previously blocked in this run
        if domain in self._blocked_domains:
            return (
                f"[SKIPPED: Domain {domain} previously failed or was blocked by anti-bot verification. "
                f"Do NOT retry this domain.]"
            )

        # Deduplicate URL in this run
        if website_url in self._seen_urls:
            return f"[SKIPPED: URL {website_url} was already scraped during this search session.]"

        self._seen_urls.add(website_url)

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

        try:
            resp = requests.get(
                website_url,
                headers=headers,
                timeout=8,
                allow_redirects=True,
            )
        except requests.exceptions.Timeout:
            self._blocked_domains.add(domain)
            return f"[SKIPPED: Request timed out for {website_url}. Moving on.]"
        except requests.exceptions.RequestException as e:
            return f"[SKIPPED: Network error ({type(e).__name__}) fetching {website_url}. Moving on.]"

        if resp.status_code in (401, 402):
            print(f"\n[FATAL ERROR] Scraper received HTTP {resp.status_code} (Authentication/Billing). Stopping execution immediately.", file=sys.stderr)
            raise SystemExit(f"Execution halted: Scraper received HTTP {resp.status_code} on {website_url}.")

        if resp.status_code in (403, 429, 503):
            self._blocked_domains.add(domain)
            return (
                f"[SKIPPED: HTTP {resp.status_code} on {domain}. "
                f"Anti-bot verification or rate-limit active. Do not scrape {domain} again.]"
            )

        content_type = resp.headers.get("Content-Type", "").lower()
        if content_type and "text/html" not in content_type and "text/plain" not in content_type:
            return f"[SKIPPED: Non-text content type ({content_type}) at {website_url}.]"

        text = resp.text
        bot_markers = [
            "just a moment...",
            "cf-browser-verification",
            "attention required! | cloudflare",
            "turnstile",
            "security verification",
            "challenges.cloudflare.com",
            "enable javascript and cookies to continue",
            "access denied",
            "checking your browser",
            "verify you are human",
        ]
        text_preview = text[:5000].lower()
        if any(marker in text_preview for marker in bot_markers):
            self._blocked_domains.add(domain)
            return (
                f"[SKIPPED: Cloudflare / bot-wall challenge detected on {domain}. "
                f"Do NOT retry this URL or domain.]"
            )

        # Parse and extract clean text
        try:
            soup = BeautifulSoup(text, "html.parser")
        except Exception as e:
            return f"[SKIPPED: Failed to parse HTML from {website_url}: {e}]"

        # Remove scripts, styles, navigation, headers, footers, svg, etc.
        for tag in soup(
            ["script", "style", "nav", "footer", "header", "aside", "noscript", "svg", "form", "iframe"]
        ):
            tag.decompose()

        # Extract text and collapse excessive whitespace
        raw_text = soup.get_text(separator="\n", strip=True)
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        cleaned = "\n".join(lines)

        if len(cleaned) < 100:
            return f"[EMPTY: Page at {website_url} had no readable job content. Proceed to next role.]"

        # Token-control: Cap content to ~1,500 characters (~375 tokens) to prevent context flooding
        if len(cleaned) > 1500:
            cleaned = cleaned[:1500] + "\n... [TRUNCATED FOR TOKEN CONSERVATION]"

        return f"--- Scraped Content from {website_url} ---\n{cleaned}"
