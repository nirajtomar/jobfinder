"""Tune the CV for a specific job description using Claude.

Rules enforced:
- No double dashes (em dashes ok, hyphens in compounds ok)
- No Oxford comma or comma before 'and'
- Indian English spelling (programme not program, etc.)
- Short punchy bullet points, action verb first
- No filler phrases, no AI-sounding fluff
- ATS keyword matching for the specific JD
"""

import json
import re
import anthropic


SYSTEM_PROMPT = """You are an expert CV writer who has worked in Indian recruitment for 15 years.
You write sharp, honest, human CVs that get shortlisted.

Your rules (non-negotiable):
- Bullet points start with a strong past-tense action verb (Led, Built, Cut, Drove, Shipped, etc.)
- Numbers wherever possible — percentages, team sizes, revenue, timelines
- No double dashes (-- is banned; use a single hyphen or restructure)
- No comma before 'and' (no Oxford comma)
- Indian English: 'programme' not 'program', 'organisation' not 'organization', etc.
- No filler: remove 'responsible for', 'assisted with', 'helped to', 'worked on', 'was involved in'
- No corporate buzzwords: no 'leveraged', 'synergised', 'holistic', 'robust', 'dynamic', 'passionate'
- Max 5-6 bullet points per role, only the strongest ones
- Summary section: 3 sentences, no more. Specific, confident, not generic.
- Keep it factual. Do not invent achievements not implied by the original CV.
- Output ONLY the rewritten CV sections as JSON, no explanation."""


def tune_for_jd(cv_text: str, job: dict, profile: dict, client: anthropic.Anthropic) -> dict:
    """Return a dict with rewritten CV sections tuned for this specific job."""

    jd = job.get("description", "")
    jd_title = job.get("title", "")
    company = job.get("company", "")

    prompt = f"""Rewrite this candidate's CV to maximise their chances for the role below.

TARGET ROLE: {jd_title} at {company}

JOB DESCRIPTION:
{jd[:3000]}

ORIGINAL CV:
{cv_text}

Tasks:
1. Extract the top 12 ATS keywords from the JD (skills, tools, methodologies the JD emphasises).
2. Rewrite the professional summary (3 sentences) to mirror the JD language naturally.
3. Rewrite each work experience entry — keep facts, improve phrasing, weave in relevant JD keywords where truthful.
4. Rewrite skills section to front-load the most JD-relevant skills.
5. Keep education unchanged (just return it as-is).

Return this exact JSON structure:
{{
  "ats_keywords": ["kw1", "kw2", ...],
  "keyword_coverage_score": 0-100,
  "summary": "3-sentence professional summary",
  "experience": [
    {{
      "company": "Company Name",
      "title": "Job Title",
      "duration": "Month Year - Month Year",
      "bullets": ["bullet1", "bullet2", ...]
    }}
  ],
  "skills": {{
    "technical": ["skill1", ...],
    "tools": ["tool1", ...],
    "soft": ["skill1", ...]
  }},
  "education": [
    {{
      "degree": "",
      "institution": "",
      "year": ""
    }}
  ],
  "certifications": ["cert1", ...],
  "tuning_notes": "2-3 sentences on what was changed and why"
}}"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    tuned = json.loads(raw)
    tuned["job"] = job
    return tuned


def _sanitise(text: str) -> str:
    """Remove double dashes and other banned patterns."""
    text = re.sub(r"--+", "-", text)
    # Remove Oxford comma before 'and'
    text = re.sub(r",\s*and\s", " and ", text)
    return text


def sanitise_all(tuned: dict) -> dict:
    """Run sanitisation over all text fields in the tuned CV dict."""
    import copy
    result = copy.deepcopy(tuned)

    result["summary"] = _sanitise(result.get("summary", ""))

    for exp in result.get("experience", []):
        exp["bullets"] = [_sanitise(b) for b in exp.get("bullets", [])]

    return result
