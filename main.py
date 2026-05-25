#!/usr/bin/env python3
"""JobFinder — CV-driven job matching and ATS-tuned CV generator.

Usage:
    python main.py
"""

import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
import questionary

import anthropic

from cv_parser import download_and_parse
from profile_extractor import extract_profile
from job_finder import search_all, rank_and_explain
from cv_tuner import tune_for_jd, sanitise_all
from cv_generator import generate_docx

load_dotenv()
console = Console()


def get_credentials():
    anthropic_key = os.getenv("ANTHROPIC_API_KEY")
    if not anthropic_key:
        anthropic_key = questionary.text("Enter your Anthropic API key:").ask()

    apify_token = os.getenv("APIFY_API_TOKEN")
    if not apify_token:
        apify_token = questionary.text("Enter your Apify API token:").ask()

    return anthropic_key, apify_token


def gather_preferences(profile: dict) -> dict:
    console.print("\n[bold blue]Tell me about what you are looking for[/bold blue]\n")

    desired_role = questionary.text(
        "What role are you targeting?",
        default=profile.get("current_title", ""),
    ).ask()

    location = questionary.text(
        "Preferred location (city or 'Remote' or 'India')?",
        default=profile.get("location", "India"),
    ).ask()

    salary = questionary.text(
        "Salary expectation (e.g. '25-35 LPA' or '$120k-$150k')?",
    ).ask()

    work_mode = questionary.select(
        "Work mode preference?",
        choices=["Any", "Remote", "Hybrid", "On-site"],
    ).ask()

    notes = questionary.text(
        "Anything else — preferred industries, company size, things to avoid? (optional)",
    ).ask()

    return {
        "desired_role": desired_role,
        "location": location,
        "salary_expectation": salary,
        "work_mode": work_mode.lower(),
        "notes": notes or "",
    }


def show_profile(profile: dict):
    console.print(Panel.fit(
        f"[bold]{profile.get('name', 'Unknown')}[/bold]\n"
        f"{profile.get('current_title', '')} | {profile.get('total_experience_years', '?')} years experience\n"
        f"Location: {profile.get('location', 'N/A')}\n"
        f"Seniority: {profile.get('inferred_seniority', 'N/A')}\n\n"
        f"[italic]{profile.get('inferred_aspirations', '')}[/italic]",
        title="Parsed Profile",
        border_style="blue",
    ))

    skill_table = Table(title="Skills & Domains", show_header=False)
    skill_table.add_column("Key", style="bold")
    skill_table.add_column("Value")
    skill_table.add_row("Core domains", ", ".join(profile.get("core_domains", [])))
    skill_table.add_row("Skills", ", ".join(profile.get("skills", [])[:10]))
    skill_table.add_row("Strengths", ", ".join(profile.get("strengths", [])))
    console.print(skill_table)


def show_ranked_jobs(ranked: list):
    table = Table(title="Top Job Matches", show_lines=True)
    table.add_column("#", width=3)
    table.add_column("Role", style="bold", width=28)
    table.add_column("Company", width=20)
    table.add_column("Fit", width=5)
    table.add_column("Salary", width=18)
    table.add_column("Source", width=10)

    for i, job in enumerate(ranked, 1):
        score = job.get("fit_score", 0)
        score_color = "green" if score >= 8 else "yellow" if score >= 6 else "red"
        table.add_row(
            str(i),
            job.get("title", "")[:28],
            job.get("company", "")[:20],
            f"[{score_color}]{score}/10[/{score_color}]",
            job.get("salary", "N/A")[:18],
            job.get("source", ""),
        )

    console.print(table)

    for i, job in enumerate(ranked, 1):
        console.print(f"\n[bold]{i}. {job.get('title')} at {job.get('company')}[/bold]")
        console.print(f"   {job.get('fit_summary', '')}")
        console.print(f"   [green]Why apply:[/green] {job.get('why_apply', '')}")
        if job.get("url"):
            console.print(f"   [link]{job.get('url')}[/link]")


def pick_jobs_to_tune(ranked: list) -> list:
    choices = [
        questionary.Choice(
            title=f"{job.get('title')} at {job.get('company')} (fit: {job.get('fit_score')}/10)",
            value=i,
        )
        for i, job in enumerate(ranked)
    ]
    indices = questionary.checkbox(
        "Which jobs should I tune your CV for?",
        choices=choices,
    ).ask()
    return [ranked[i] for i in (indices or [])]


def main():
    console.print(Panel(
        "[bold blue]JobFinder[/bold blue]\nCV-driven job matching and ATS-ready CV generator",
        border_style="blue",
    ))

    anthropic_key, apify_token = get_credentials()
    client = anthropic.Anthropic(api_key=anthropic_key)

    # Step 1: CV input
    drive_link = questionary.text(
        "Paste your Google Drive CV link (make sure it's set to 'Anyone with link can view'):",
    ).ask()

    console.print("\n[bold]Downloading and parsing your CV...[/bold]")
    try:
        cv_text = download_and_parse(drive_link)
        console.print(f"  Extracted {len(cv_text)} characters from CV")
    except Exception as e:
        console.print(f"[red]Failed to parse CV: {e}[/red]")
        sys.exit(1)

    # Step 2: Profile extraction
    console.print("[bold]Extracting your career profile...[/bold]")
    try:
        profile = extract_profile(cv_text, client)
    except Exception as e:
        console.print(f"[red]Profile extraction failed: {e}[/red]")
        sys.exit(1)

    show_profile(profile)

    # Step 3: Preferences
    preferences = gather_preferences(profile)

    # Step 4: Job search
    console.print("\n[bold]Searching jobs across LinkedIn, Indeed, Naukri and Glassdoor...[/bold]")
    try:
        all_jobs = search_all(profile, preferences, apify_token, max_per_source=10)
    except Exception as e:
        console.print(f"[yellow]Job search error: {e}[/yellow]")
        all_jobs = []

    if not all_jobs:
        console.print("[yellow]No jobs found. Check your Apify token and try again.[/yellow]")
        sys.exit(1)

    console.print(f"\n[bold]Ranking {len(all_jobs)} jobs by fit...[/bold]")
    ranked = rank_and_explain(all_jobs, profile, preferences, client)

    show_ranked_jobs(ranked)

    # Step 5: CV tuning
    to_tune = pick_jobs_to_tune(ranked)

    if not to_tune:
        console.print("\nNo jobs selected for tuning. Exiting.")
        sys.exit(0)

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    for job in to_tune:
        safe_name = f"{job.get('title', 'job').replace(' ', '_')}_{job.get('company', '').replace(' ', '_')}"
        safe_name = "".join(c for c in safe_name if c.isalnum() or c == "_")[:60]

        console.print(f"\n[bold]Tuning CV for: {job.get('title')} at {job.get('company')}...[/bold]")

        try:
            tuned = tune_for_jd(cv_text, job, profile, client)
            tuned = sanitise_all(tuned)
        except Exception as e:
            console.print(f"[red]CV tuning failed: {e}[/red]")
            continue

        docx_path = str(output_dir / f"cv_{safe_name}.docx")
        json_path = str(output_dir / f"tuning_notes_{safe_name}.json")

        generate_docx(tuned, profile, docx_path)

        # Save tuning notes as reference
        with open(json_path, "w") as f:
            notes = {
                "job": job,
                "ats_keywords": tuned.get("ats_keywords", []),
                "keyword_coverage_score": tuned.get("keyword_coverage_score"),
                "tuning_notes": tuned.get("tuning_notes"),
            }
            json.dump(notes, f, indent=2)

        console.print(f"  [green]CV saved:[/green] {docx_path}")
        console.print(f"  [green]Notes saved:[/green] {json_path}")
        console.print(f"  ATS keyword coverage: [bold]{tuned.get('keyword_coverage_score', 'N/A')}%[/bold]")
        console.print(f"  Keywords matched: {', '.join(tuned.get('ats_keywords', [])[:8])}")
        if tuned.get("tuning_notes"):
            console.print(f"  Note: {tuned['tuning_notes']}")

    console.print("\n[bold green]Done! Your tuned CVs are in the 'output/' folder.[/bold green]")


if __name__ == "__main__":
    main()
