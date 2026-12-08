"""Single-command profile builder: python build.py

Generates the minimal animated SVG sections (hero.svg, stats.svg), README.md,
and local preview.html while preserving derived portrait assets and daily snapshots.
"""

from __future__ import annotations

import argparse
import html
import json
from typing import Any

from config import ASSETS_DIR, BASE_DIR, load_profile_config
from github_data import fetch_and_save_github_data
from portrait import process_portrait
from svg_sections.common import xml_escape
from svg_sections.hero import build_hero_svg
from svg_sections.stats import build_stats_svg

OBSOLETE_SVGS = (
    "about.svg",
    "header-about.svg",
    "header-stats.svg",
    "header-connect.svg",
    "divider.svg",
    "footer.svg",
    "badge-github.svg",
    "badge-linkedin.svg",
    "badge-email.svg",
)


def _format_projects_markdown(repos: list[dict[str, Any]]) -> str:
    if not repos:
        return "_No public non-fork repositories available._"
    lines: list[str] = []
    for r in repos[:4]:
        name = r["name"]
        url = r["url"]
        techs = r.get("technologies") or ([r["language"]] if r.get("language") else [])
        tech_str = " · ".join(techs)
        desc = r.get("description") or "No description provided."
        tech_suffix = f" — `{tech_str}`" if tech_str else ""
        lines.append(f"- **[{name}]({url})**{tech_suffix}\n  {desc}")
    return "\n\n".join(lines)


def _format_projects_html(repos: list[dict[str, Any]]) -> str:
    if not repos:
        return "<p>No public non-fork repositories available.</p>"
    items: list[str] = []
    for r in repos[:4]:
        name = html.escape(r["name"])
        url = html.escape(r["url"])
        techs = r.get("technologies") or ([r["language"]] if r.get("language") else [])
        tech_html = (
            f' &mdash; <code>{html.escape(" · ".join(techs))}</code>' if techs else ""
        )
        desc = html.escape(r.get("description") or "No description provided.")
        items.append(
            f'<li><p><a href="{url}" target="_blank" rel="noopener"><strong>{name}</strong></a>'
            f"{tech_html}<br />{desc}</p></li>"
        )
    return f'<ul class="projects">\n      {"".join(items)}\n    </ul>'


def _build_readme(config, github_data: dict[str, Any]) -> str:
    name_esc = xml_escape(config.name)
    edu_esc = xml_escape(config.education_line)
    projects_md = _format_projects_markdown(github_data.get("featured_repos", []))

    return f"""<p align="center">
  <img src="assets/hero.svg" width="100%" alt="{name_esc} — {edu_esc}" />
</p>

## About

{config.about_summary}

## Featured Projects

{projects_md}

## GitHub Activity

<p align="center">
  <img src="assets/stats.svg" width="100%" alt="GitHub contribution activity, repository counts, and language distribution for @{xml_escape(config.username)}" />
</p>

## Contact

[GitHub]({config.github_url}) · [LinkedIn]({config.linkedin_url}) · [{config.email}]({config.email_url})
"""


def _build_preview_html(config, github_data: dict[str, Any]) -> str:
    """Create a standalone local preview matching GitHub's native README presentation."""
    name_esc = html.escape(config.name)
    edu_esc = html.escape(config.education_line)
    about_esc = html.escape(config.about_summary)
    projects_html = _format_projects_html(github_data.get("featured_repos", []))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{name_esc} (@{html.escape(config.username)}) — GitHub Profile Preview</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 32px 16px 56px;
      background: #0d1117;
      color: #e6edf3;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      line-height: 1.6;
    }}
    .gh-shell {{
      max-width: 960px;
      margin: 0 auto;
      border: 1px solid #30363d;
      border-radius: 6px;
      background: #0d1117;
      padding: 24px 32px 32px;
    }}
    .gh-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      color: #8b949e;
      padding-bottom: 12px;
      margin-bottom: 20px;
      border-bottom: 1px solid #21262d;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .section-img {{
      width: 100%;
      max-width: 1000px;
      height: auto;
      display: block;
      margin: 0 auto;
    }}
    h2 {{
      font-size: 20px;
      font-weight: 600;
      color: #e6edf3;
      padding-bottom: 6px;
      margin: 28px 0 14px;
      border-bottom: 1px solid #21262d;
    }}
    p {{
      margin: 0 0 14px;
      color: #c9d1d9;
      font-size: 15px;
    }}
    a {{
      color: #82b1ff;
      text-decoration: none;
    }}
    a:hover {{
      text-decoration: underline;
    }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12.5px;
      background: #161b22;
      border: 1px solid #26304a;
      color: #b8a5f5;
      padding: 2px 6px;
      border-radius: 5px;
    }}
    ul.projects {{
      margin: 0 0 8px;
      padding-left: 20px;
    }}
    ul.projects li {{
      margin-bottom: 12px;
    }}
    ul.projects li p {{
      margin: 0;
    }}
    .contact-row {{
      font-size: 15px;
      color: #8b949e;
      margin-top: 6px;
    }}
    @media (max-width: 600px) {{
      body {{ padding: 12px 6px 32px; }}
      .gh-shell {{ padding: 14px 16px 20px; }}
    }}
  </style>
</head>
<body>
  <main class="gh-shell">
    <div class="gh-bar">
      <span>{html.escape(config.username)} / README.md</span>
      <span>Local Preview</span>
    </div>
    <img class="section-img" src="assets/hero.svg" alt="{name_esc} — {edu_esc}" />

    <h2>About</h2>
    <p>{about_esc}</p>

    <h2>Featured Projects</h2>
    {projects_html}

    <h2>GitHub Activity</h2>
    <img class="section-img" src="assets/stats.svg" alt="GitHub statistics for @{html.escape(config.username)}" />

    <h2>Contact</h2>
    <p class="contact-row">
      <a href="{html.escape(config.github_url)}" target="_blank" rel="noopener">GitHub</a> ·
      <a href="{html.escape(config.linkedin_url)}" target="_blank" rel="noopener">LinkedIn</a> ·
      <a href="{html.escape(config.email_url)}">{html.escape(config.email)}</a>
    </p>
  </main>
</body>
</html>
"""


def build_all(force_portrait: bool = False, use_cache: bool = False) -> dict[str, object]:
    """Run the full build pipeline and write the refined SVGs, README, and preview."""
    config = load_profile_config()
    if not config.name or not config.username:
        raise ValueError("Profile name and GitHub username must be provided.")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for obsolete in OBSOLETE_SVGS:
        p = ASSETS_DIR / obsolete
        if p.exists():
            p.unlink()

    portrait_res = process_portrait(force=force_portrait)
    github_data = fetch_and_save_github_data(username=config.username, use_cache=use_cache)

    svg_outputs: dict[str, str] = {
        "hero.svg": build_hero_svg(config),
        "stats.svg": build_stats_svg(config, github_data),
    }

    written_files: dict[str, int] = {}
    for fname, content in svg_outputs.items():
        out_path = ASSETS_DIR / fname
        out_path.write_text(content, encoding="utf-8")
        written_files[f"assets/{fname}"] = out_path.stat().st_size

    readme_path = BASE_DIR / "README.md"
    readme_path.write_text(_build_readme(config, github_data), encoding="utf-8")

    preview_path = BASE_DIR / "preview.html"
    preview_path.write_text(_build_preview_html(config, github_data), encoding="utf-8")

    return {
        "portrait": portrait_res,
        "github_api_mode": github_data.get("api_mode"),
        "assets_bytes": written_files,
        "readme": str(readme_path.name),
        "preview": str(preview_path.name),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build animated GitHub profile README and SVGs.")
    parser.add_argument("--force-portrait", action="store_true", help="Reprocess source photo if available.")
    parser.add_argument("--cached", action="store_true", help="Reuse cached data/github_stats.json.")
    args = parser.parse_args()

    summary = build_all(force_portrait=args.force_portrait, use_cache=args.cached)
    print(json.dumps(summary, indent=2))
