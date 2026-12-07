"""Single-command profile builder: python build.py

Generates all animated SVG sections, contact badges, README.md, and local preview.html.
Separates portrait processing (reusing derived WebP/dot assets when present) from
daily GitHub statistics fetching.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from config import ASSETS_DIR, BASE_DIR, load_profile_config
from github_data import fetch_and_save_github_data
from portrait import process_portrait
from svg_sections.about import build_about_svg
from svg_sections.badges import build_contact_badges
from svg_sections.chrome import (
    build_divider_svg,
    build_footer_svg,
    build_section_header_svg,
)
from svg_sections.common import xml_escape
from svg_sections.hero import build_hero_svg
from svg_sections.stats import build_stats_svg


def _build_readme(config) -> str:
    name_esc = xml_escape(config.name)
    return f"""<div align="center">

<img src="assets/hero.svg" width="100%" alt="{name_esc} — {xml_escape(config.role_line)} animated hero card" />

<br />

<img src="assets/divider.svg" width="100%" alt="" />

<img src="assets/header-about.svg" width="100%" alt="About Me and Featured Projects section header" />

<img src="assets/about.svg" width="100%" alt="Personalised developer ID card for {name_esc} and featured public GitHub repositories" />

<br />

<img src="assets/divider.svg" width="100%" alt="" />

<img src="assets/header-stats.svg" width="100%" alt="GitHub Statistics and Analytics section header" />

<img src="assets/stats.svg" width="100%" alt="GitHub statistics dashboard, 30-day activity charts, language bytes, and star distribution for @{xml_escape(config.username)}" />

<br />

<img src="assets/divider.svg" width="100%" alt="" />

<img src="assets/header-connect.svg" width="100%" alt="Connect With Me section header" />

[![GitHub — @{xml_escape(config.username)}](assets/badge-github.svg)]({config.github_url})
[![LinkedIn — {name_esc}](assets/badge-linkedin.svg)]({config.linkedin_url})
[![Email — {xml_escape(config.email)}](assets/badge-email.svg)]({config.email_url})

<br /><br />

<img src="assets/footer.svg" width="100%" alt="{name_esc} profile footer — {xml_escape(config.tagline)}" />

</div>
"""


def _build_preview_html(config) -> str:
    """Create a standalone local preview simulating GitHub README presentation at desktop and mobile widths."""
    name_esc = xml_escape(config.name)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{name_esc} (@{xml_escape(config.username)}) — GitHub Profile Preview</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 32px 16px 56px;
      background: #0d1117;
      color: #e6edf3;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }}
    .gh-shell {{
      max-width: 980px;
      margin: 0 auto;
      border: 1px solid #30363d;
      border-radius: 12px;
      background: #0d1117;
      padding: 24px;
    }}
    .gh-bar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 13px;
      color: #8b949e;
      padding-bottom: 14px;
      margin-bottom: 18px;
      border-bottom: 1px solid #21262d;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .stack {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
    }}
    .section-img {{
      width: 100%;
      max-width: 1000px;
      height: auto;
      display: block;
    }}
    .badges {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 12px;
      margin: 10px 0 8px;
    }}
    .badges a {{
      display: inline-block;
      line-height: 0;
      text-decoration: none;
    }}
    .badges img {{
      height: 38px;
      width: auto;
      display: block;
    }}
    @media (max-width: 600px) {{
      body {{ padding: 12px 6px 32px; }}
      .gh-shell {{ padding: 12px; border-radius: 8px; }}
    }}
  </style>
</head>
<body>
  <main class="gh-shell">
    <div class="gh-bar">
      <span>{xml_escape(config.username)} / README.md</span>
      <span>Local Static Preview (Zero JS)</span>
    </div>
    <div class="stack">
      <img class="section-img" src="assets/hero.svg" alt="{name_esc} — {xml_escape(config.role_line)} animated hero card" />
      <img class="section-img" src="assets/divider.svg" alt="" />
      <img class="section-img" src="assets/header-about.svg" alt="About Me and Featured Projects section header" />
      <img class="section-img" src="assets/about.svg" alt="Personalised developer ID card for {name_esc} and featured public GitHub repositories" />
      <img class="section-img" src="assets/divider.svg" alt="" />
      <img class="section-img" src="assets/header-stats.svg" alt="GitHub Statistics and Analytics section header" />
      <img class="section-img" src="assets/stats.svg" alt="GitHub statistics dashboard for @{xml_escape(config.username)}" />
      <img class="section-img" src="assets/divider.svg" alt="" />
      <img class="section-img" src="assets/header-connect.svg" alt="Connect With Me section header" />
      <div class="badges">
        <a href="{config.github_url}" target="_blank" rel="noopener"><img src="assets/badge-github.svg" alt="GitHub — @{xml_escape(config.username)}" /></a>
        <a href="{config.linkedin_url}" target="_blank" rel="noopener"><img src="assets/badge-linkedin.svg" alt="LinkedIn — {name_esc}" /></a>
        <a href="{config.email_url}"><img src="assets/badge-email.svg" alt="Email — {xml_escape(config.email)}" /></a>
      </div>
      <img class="section-img" src="assets/footer.svg" alt="{name_esc} profile footer" />
    </div>
  </main>
</body>
</html>
"""


def build_all(force_portrait: bool = False, use_cache: bool = False) -> dict[str, object]:
    """Run the full build pipeline and write all SVG, Markdown, and preview outputs."""
    config = load_profile_config()
    if not config.name or not config.username:
        raise ValueError("Profile name and GitHub username must be provided.")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    portrait_res = process_portrait(force=force_portrait)
    github_data = fetch_and_save_github_data(username=config.username, use_cache=use_cache)

    svg_outputs: dict[str, str] = {
        "hero.svg": build_hero_svg(config),
        "about.svg": build_about_svg(config, github_data),
        "stats.svg": build_stats_svg(config, github_data),
        "header-about.svg": build_section_header_svg(
            "hdrAbout",
            "About Me & Featured Projects",
            "Developer identity card and highlighted public repositories",
            config,
            seed=17,
        ),
        "header-stats.svg": build_section_header_svg(
            "hdrStats",
            "GitHub Statistics & Analytics",
            "Live repository metrics, 30-day activity trends, and language breakdown",
            config,
            seed=29,
        ),
        "header-connect.svg": build_section_header_svg(
            "hdrConnect",
            "Connect With Me",
            "Open to building intelligent systems, agentic AI workflows, and collaborations",
            config,
            seed=43,
        ),
        "divider.svg": build_divider_svg(config),
        "footer.svg": build_footer_svg(config, github_data.get("date_utc", "")),
    }
    svg_outputs.update(build_contact_badges(config))

    written_files: dict[str, int] = {}
    for fname, content in svg_outputs.items():
        out_path = ASSETS_DIR / fname
        out_path.write_text(content, encoding="utf-8")
        written_files[f"assets/{fname}"] = out_path.stat().st_size

    readme_path = BASE_DIR / "README.md"
    readme_path.write_text(_build_readme(config), encoding="utf-8")

    preview_path = BASE_DIR / "preview.html"
    preview_path.write_text(_build_preview_html(config), encoding="utf-8")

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
