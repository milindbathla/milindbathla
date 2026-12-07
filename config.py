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
    """Deep Blue and Lavender colour palette."""

    bg_primary: str = "#070B1F"
    bg_secondary: str = "#101B3D"
    bg_card: str = "#0C1430"
    bg_card_elevated: str = "#131E44"
    deep_blue: str = "#2448A8"
    lavender: str = "#B8A5F5"
    soft_blue: str = "#82B1FF"
    text_primary: str = "#F0EEFF"
    text_secondary: str = "#A5AEC8"
    border_subtle: str = "#2C438A"
    # Colour-blind-safe 3-colour chart palette harmonized with Deep Blue & Lavender
    chart_colors: tuple[str, str, str] = ("#82B1FF", "#B8A5F5", "#5CE1E6")


@dataclass(frozen=True)
class ProfileConfig:
    """User-supplied profile metadata (source of truth)."""

    name: str = "Milind Bathla"
    username: str = "milindbathla"
    role_line: str = "Software Developer & Agentic AI Enthusiast"
    id_role_line: str = "Software Developer"
    extra_line: str = "Undergraduate at IIT Kanpur"
    tagline: str = "Turning Ideas into Intelligent Systems"
    phrases: tuple[str, str, str] = (
        "Building Intelligent Systems",
        "Exploring Agentic AI",
        "Engineering Scalable Solutions",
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
    role = (
        os.environ.get("PROFILE_ROLE_OVERRIDE", "").strip()
        or "Software Developer & Agentic AI Enthusiast"
    )
    id_role = (
        os.environ.get("PROFILE_ID_ROLE_OVERRIDE", "").strip() or "Software Developer"
    )
    return ProfileConfig(name=name, role_line=role, id_role_line=id_role)


SECTION_WIDTH = 1000
HERO_HEIGHT = 480
ABOUT_HEIGHT = 540
STATS_HEIGHT = 680
HEADER_HEIGHT = 76
DIVIDER_HEIGHT = 28
FOOTER_HEIGHT = 120
