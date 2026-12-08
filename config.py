"""Central configuration for Milind Bathla's animated GitHub profile."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
DERIVED_DIR = ASSETS_DIR / "derived"
DATA_DIR = BASE_DIR / "data"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"

SOURCE_PHOTO_CANDIDATES = ("me.png", "my.jpg", "me.jpg", "me.jpeg", "me.webp")

PORTRAIT_WEBP_PATH = DERIVED_DIR / "portrait.webp"
HEADSHOT_WEBP_PATH = DERIVED_DIR / "headshot.webp"
INTRO_DOTS_PATH = DERIVED_DIR / "intro_dots.json"

GITHUB_STATS_PATH = DATA_DIR / "github_stats.json"
HISTORY_PATH = DATA_DIR / "history.json"


@dataclass(frozen=True)
class ThemePalette:
    """Minimal GitHub-aligned dark navy, deep blue, and muted lavender palette."""

    bg_primary: str = "#0D1117"
    bg_secondary: str = "#0F1629"
    bg_card: str = "#111827"
    bg_card_elevated: str = "#161F33"
    deep_blue: str = "#2448A8"
    lavender: str = "#B8A5F5"
    soft_blue: str = "#82B1FF"
    text_primary: str = "#F0EEFF"
    text_secondary: str = "#9BA5BE"
    border_subtle: str = "#24304D"
    # Muted, colorblind-safe chart palette aligned with Deep Blue & Lavender
    chart_colors: tuple[str, str, str, str] = ("#82B1FF", "#B8A5F5", "#56B6C2", "#536895")


@dataclass(frozen=True)
class ProfileConfig:
    """Factual user-supplied profile metadata."""

    name: str = "Milind Bathla"
    username: str = "milindbathla"
    education_line: str = "Mechanical Engineering Undergraduate, IIT Kanpur"
    about_summary: str = (
        "I'm a Mechanical Engineering undergraduate at IIT Kanpur interested in "
        "software engineering, agentic AI and system design."
    )
    interests_line: str = "Software Engineering, Agentic AI, System Design"
    phrases: tuple[str, str, str] = (
        "Software Engineering",
        "Agentic AI",
        "System Design",
    )
    github_url: str = "https://github.com/milindbathla"
    linkedin_url: str = "https://www.linkedin.com/in/milind-bathla-613045398/"
    email: str = "milindbathla25@iitk.ac.in"
    theme: ThemePalette = field(default_factory=ThemePalette)

    @property
    def email_url(self) -> str:
        return f"mailto:{self.email}"


def load_profile_config() -> ProfileConfig:
    """Load profile config, respecting optional layout-testing env overrides."""
    name = os.environ.get("PROFILE_NAME_OVERRIDE", "").strip() or "Milind Bathla"
    education = (
        os.environ.get("PROFILE_EDUCATION_OVERRIDE", "").strip()
        or "Mechanical Engineering Undergraduate, IIT Kanpur"
    )
    interests = (
        os.environ.get("PROFILE_INTERESTS_OVERRIDE", "").strip()
        or "Software Engineering, Agentic AI, System Design"
    )
    return ProfileConfig(
        name=name,
        education_line=education,
        interests_line=interests,
    )


SECTION_WIDTH = 1000
HERO_HEIGHT = 450
STATS_HEIGHT = 360
