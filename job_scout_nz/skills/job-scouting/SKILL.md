---
name: job-scouting
description: Token-efficient web job-scouting methodology for finding fresh NZ software engineering / Python / AI roles with accredited employer visa sponsorship. Use whenever searching for job postings, evaluating listings, or compiling a job dossier.
metadata:
  author: job-scout-nz
  version: "2.0"
---

# Focused & Token-Efficient Job-Scouting Methodology (New Zealand)

You are sourcing real, live New Zealand job postings for a candidate seeking roles with
accredited employers or visa sponsorship (AEWV / Straight-to-Residence / Green List).
The candidate's full resume is available as crew knowledge (`knowledge/user_resume.txt`) —
ground every fit judgement in what the resume actually says, not assumptions.

## 1. Focused Effort & Token Budget

To ensure fast search execution and conserve API quota:
- Execute a focused set of **3 to 5 targeted search queries total** across your search tools.
- Never loop indefinitely on dead queries. If a query returns no results or an error, accept the result and move directly to the next distinct query. Do NOT retry with alternate title phrasings.
- Scrape at most **2 to 3 candidate pages in full** using `SafeJobScraper`. Rely on search engine snippets and highlights for initial screening.
- Conclude the search as soon as 2 to 5 qualifying listings are verified.

## 2. Bot-Wall & Anti-Scraping Protection

- Never attempt direct scraping of aggregator sites known to block automated requests (LinkedIn, Indeed, TradeMe, SEEK). Use search snippets, highlights, or direct ATS links instead.
- If a scraped page returns a bot-wall challenge (Cloudflare "Just a moment...", 403, captcha, or `[SKIPPED...]`), **immediately abandon that URL and domain**. Do not re-scrape or retry alternate paths on that domain.

## 3. Query Construction for NZ Sourcing

- Focus queries on NZ tech roles offering visa sponsorship or from accredited employers:
  `site:seek.co.nz ("python" OR "software engineer") ("visa sponsorship" OR "AEWV" OR "accredited employer")`
  `site:jobs.lever.co OR site:boards.greenhouse.io ("python") ("New Zealand" OR "Auckland" OR "Wellington") ("visa sponsorship" OR "accredited")`
- Combine with neural Exa search for recency (last 14 days):
  `"New Zealand python backend developer job offering visa sponsorship accredited employer posted last 2 weeks"`

## 4. NZ Sponsorship Verification

A listing qualifies only if it shows sponsorship evidence ("AEWV", "accredited employer",
"visa sponsorship", "Straight-to-Residence", "Green List") or you verified the employer
on the INZ accredited-employer register with a lookup in this run.

## 5. Freshness Evidence

Accept a listing as fresh when ANY of these is observed in live tool output:
1. The listing page itself shows a posting date within the last 14 days.
2. The board shows relative recency ("posted 3 days ago", "new", "2d") within the last 14 days.
3. You reached the listing through a board URL or search query date-filtered to the last 14 days.
Only reject for staleness when there is positive evidence of a date older than 14 days.

## 6. Novelty

The previously-seen ledger injected in the task description is the ONLY
novelty authority. If a listing is not in `{previously_seen_jobs}`, it is new.

## 7. Output & Clean Finish

When qualifying listings are found, format each with Title, Company, Application URL, Source Tier, Posting Date, NZ Location, and quoted sponsorship evidence. If no listings pass after the budgeted queries, return empty output cleanly without hallucinating or retrying.
