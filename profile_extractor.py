"""Extract structured career profile from raw CV text using Claude."""

import re
import json
import anthropic


def extract_profile(cv_text: str, client: anthropic.Anthropic) -> dict:
    """Return a structured dict with skills, experience, education, and inferred aspirations."""

    system = (
        "You are a career counsellor who reads CVs and extracts structured information. "
        "Return ONLY valid JSON, no markdown, no explanation."
    )

    prompt = f"""Extract the following from this CV and return as JSON:

{{
  "name": "full name",
  "current_title": "most recent job title",
  "total_experience_years": number,
  "skills": ["skill1", "skill2"],
  "core_domains": ["domain1", "domain2"],
  "industries": ["industry1"],
  "education": [{{"degree": "", "field": "", "institution": "", "year": ""}}],
  "recent_companies": ["company1", "company2"],
  "key_achievements": ["achievement1", "achievement2"],
  "certifications": ["cert1"],
  "location": "city, country",
  "inferred_seniority": "junior|mid|senior|lead|principal",
  "inferred_aspirations": "2-3 sentence summary of where this person seems to be heading based on their trajectory",
  "strengths": ["strength1", "strength2"],
  "gaps_or_weak_areas": ["area1"]
}}

CV TEXT:
{cv_text}"""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
    return json.loads(raw)


def build_job_search_query(profile: dict, preferences: dict) -> str:
    return (
        f"{profile.get('current_title', 'professional')} with {profile.get('total_experience_years', 0)} "
        f"years experience in {', '.join(profile.get('core_domains', [])[:3])}. "
        f"Skills: {', '.join(profile.get('skills', [])[:8])}. "
        f"Looking for: {preferences.get('desired_role', 'senior role')}. "
        f"Location: {preferences.get('location', 'India')}. "
        f"Salary: {preferences.get('salary_expectation', 'not specified')}."
    )
