"""Search for jobs across LinkedIn, Indeed, Naukri, and Glassdoor using Apify."""

import os
import time
from apify_client import ApifyClient
import anthropic


ACTOR_IDS = {
    "linkedin": "curious_coder/linkedin-jobs-scraper",
    "indeed": "misceres/indeed-scraper",
    "naukri": "pratikdani/naukri-jobs-scraper",
    "glassdoor": "bebity/glassdoor-jobs-scraper",
}


def _run_actor(client: ApifyClient, actor_id: str, run_input: dict, timeout: int = 120) -> list:
    """Run an Apify actor and return dataset items."""
    try:
        run = client.actor(actor_id).call(run_input=run_input, timeout_secs=timeout)
        items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
        return items
    except Exception as e:
        print(f"  [warning] Actor {actor_id} failed: {e}")
        return []


def search_linkedin(apify: ApifyClient, keywords: str, location: str, max_jobs: int = 10) -> list:
    results = _run_actor(apify, ACTOR_IDS["linkedin"], {
        "searchTerms": [keywords],
        "location": location,
        "maxJobs": max_jobs,
    })
    return [_normalise(r, "linkedin") for r in results]


def search_indeed(apify: ApifyClient, keywords: str, location: str, max_jobs: int = 10) -> list:
    results = _run_actor(apify, ACTOR_IDS["indeed"], {
        "keyword": keywords,
        "location": location,
        "maxItems": max_jobs,
    })
    return [_normalise(r, "indeed") for r in results]


def search_naukri(apify: ApifyClient, keywords: str, location: str, max_jobs: int = 10) -> list:
    results = _run_actor(apify, ACTOR_IDS["naukri"], {
        "keyword": keywords,
        "location": location,
        "count": max_jobs,
    })
    return [_normalise(r, "naukri") for r in results]


def search_glassdoor(apify: ApifyClient, keywords: str, location: str, max_jobs: int = 10) -> list:
    results = _run_actor(apify, ACTOR_IDS["glassdoor"], {
        "keyword": keywords,
        "location": location,
        "maxItems": max_jobs,
    })
    return [_normalise(r, "glassdoor") for r in results]


def _normalise(raw: dict, source: str) -> dict:
    """Normalise job data from different scrapers into a common schema."""
    return {
        "source": source,
        "title": raw.get("title") or raw.get("jobTitle") or raw.get("name") or "",
        "company": raw.get("company") or raw.get("companyName") or raw.get("employer") or "",
        "location": raw.get("location") or raw.get("jobLocation") or "",
        "salary": raw.get("salary") or raw.get("salaryRange") or raw.get("ctc") or "Not disclosed",
        "description": (raw.get("description") or raw.get("jobDescription") or raw.get("details") or "")[:3000],
        "url": raw.get("url") or raw.get("jobUrl") or raw.get("link") or "",
        "posted_at": raw.get("postedAt") or raw.get("datePosted") or raw.get("date") or "",
        "experience_required": raw.get("experienceRequired") or raw.get("experience") or "",
    }


def search_all(profile: dict, preferences: dict, apify_token: str, max_per_source: int = 8) -> list:
    """Search all job boards and return combined results."""
    apify = ApifyClient(apify_token)

    keywords = _build_keywords(profile, preferences)
    location = preferences.get("location", "India")

    print(f"\nSearching jobs with keywords: '{keywords}' | Location: {location}")

    all_jobs = []
    sources = [
        ("LinkedIn", search_linkedin),
        ("Indeed", search_indeed),
        ("Naukri", search_naukri),
        ("Glassdoor", search_glassdoor),
    ]

    for name, fn in sources:
        print(f"  Searching {name}...")
        jobs = fn(apify, keywords, location, max_per_source)
        print(f"    Found {len(jobs)} jobs")
        all_jobs.extend(jobs)
        time.sleep(1)

    return all_jobs


def _build_keywords(profile: dict, preferences: dict) -> str:
    desired = preferences.get("desired_role", "").strip()
    if desired:
        return desired
    title = profile.get("current_title", "")
    domains = profile.get("core_domains", [])[:2]
    parts = [title] + domains
    return " ".join(filter(None, parts))


def rank_and_explain(jobs: list, profile: dict, preferences: dict, client: anthropic.Anthropic) -> list:
    """Use Claude to rank jobs by fit and add a match explanation."""
    if not jobs:
        return []

    jobs_summary = []
    for i, job in enumerate(jobs[:30]):  # Cap at 30 to stay within token budget
        jobs_summary.append(
            f"[{i}] {job['title']} at {job['company']} ({job['source']}) | "
            f"Location: {job['location']} | Salary: {job['salary']}\n"
            f"Description snippet: {job['description'][:500]}"
        )

    prompt = f"""You are a senior career coach helping rank job opportunities for this candidate.

CANDIDATE PROFILE:
- Name: {profile.get('name')}
- Current role: {profile.get('current_title')}
- Experience: {profile.get('total_experience_years')} years
- Skills: {', '.join(profile.get('skills', [])[:10])}
- Domains: {', '.join(profile.get('core_domains', []))}
- Seniority: {profile.get('inferred_seniority')}
- Aspirations: {profile.get('inferred_aspirations')}
- Strengths: {', '.join(profile.get('strengths', [])[:5])}

PREFERENCES:
- Desired role: {preferences.get('desired_role')}
- Location preference: {preferences.get('location')}
- Salary expectation: {preferences.get('salary_expectation')}
- Work mode: {preferences.get('work_mode', 'any')}
- Additional notes: {preferences.get('notes', 'none')}

JOBS (indexed 0 to {len(jobs_summary)-1}):
{chr(10).join(jobs_summary)}

Return a JSON array of the top 10 jobs ranked by fit. For each:
{{
  "index": original_index,
  "fit_score": 1-10,
  "fit_summary": "2-3 sentences why this fits the candidate, written naturally in plain English",
  "salary_match": "good|partial|unknown",
  "growth_potential": "high|medium|low",
  "why_apply": "one punchy sentence on why they should go for it"
}}

Return ONLY the JSON array."""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=3000,
        messages=[{"role": "user", "content": prompt}],
    )

    import json, re
    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    ranked_meta = json.loads(raw)
    result = []
    for meta in ranked_meta:
        job = dict(jobs[meta["index"]])
        job.update(meta)
        result.append(job)
    return result
