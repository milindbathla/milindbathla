"""Locally generated Shields.io-style SVG contact badges in Deep Blue & Lavender."""

from __future__ import annotations

from config import ProfileConfig
from svg_sections.common import (
    FONT_SANS,
    estimate_text_width,
    xml_escape,
)


def _build_badge(
    uid: str,
    label: str,
    value: str,
    icon_path: str,
    accent_color: str,
    config: ProfileConfig,
) -> str:
    theme = config.theme
    height = 38
    left_w = max(92.0, round(estimate_text_width(label, 12.0) + 42.0))
    right_w = max(110.0, round(estimate_text_width(value, 12.0) + 28.0))
    total_w = int(round(left_w + right_w))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="{height}" viewBox="0 0 {total_w} {height}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">{xml_escape(label)}: {xml_escape(value)}</title>
  <defs>
    <linearGradient id="{uid}-left" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#132152"/>
      <stop offset="100%" stop-color="{theme.deep_blue}"/>
    </linearGradient>
    <linearGradient id="{uid}-right" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0A1029"/>
      <stop offset="100%" stop-color="{theme.bg_secondary}"/>
    </linearGradient>
    <linearGradient id="{uid}-shine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.text_primary}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{theme.lavender}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{theme.text_primary}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="{uid}-clip">
      <rect x="0.75" y="0.75" width="{total_w - 1.5}" height="{height - 1.5}" rx="9"/>
    </clipPath>
  </defs>
  <style>
    @keyframes {uid}-glint {{
      0%, 60% {{ transform: translateX(-90px); opacity: 0; }}
      75% {{ opacity: 1; }}
      100% {{ transform: translateX({total_w + 40}px); opacity: 0; }}
    }}
    .{uid}-beam {{ animation: {uid}-glint 6s ease-in-out infinite; }}
  </style>
  <g clip-path="url(#{uid}-clip)">
    <rect x="0" y="0" width="{left_w}" height="{height}" fill="url(#{uid}-left)"/>
    <rect x="{left_w}" y="0" width="{right_w}" height="{height}" fill="url(#{uid}-right)"/>
    <line x1="{left_w}" y1="0" x2="{left_w}" y2="{height}" stroke="{accent_color}" stroke-opacity="0.4" stroke-width="1"/>
    <rect class="{uid}-beam" x="0" y="0" width="60" height="{height}" fill="url(#{uid}-shine)"/>
  </g>
  <rect x="0.75" y="0.75" width="{total_w - 1.5}" height="{height - 1.5}" rx="9" fill="none" stroke="{accent_color}" stroke-opacity="0.55" stroke-width="1.1"/>
  <g transform="translate(13, 11)">
    {icon_path}
  </g>
  <text x="{34 + (left_w - 34) / 2:.1f}" y="23.5" text-anchor="middle" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="12" font-weight="600">{xml_escape(label)}</text>
  <text x="{left_w + right_w / 2:.1f}" y="23.5" text-anchor="middle" fill="{accent_color}" font-family="{xml_escape(FONT_SANS)}" font-size="12" font-weight="600">{xml_escape(value)}</text>
</svg>
"""


def build_contact_badges(config: ProfileConfig) -> dict[str, str]:
    """Generate SVG markup for GitHub, LinkedIn, and Email badges."""
    theme = config.theme
    github_icon = (
        f'<path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 '
        f'0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53 '
        f'.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 '
        f'0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27 '
        f'.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 '
        f'0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" '
        f'fill="{theme.text_primary}"/>'
    )
    linkedin_icon = (
        f'<path d="M2 1.5A1.5 1.5 0 1 1 2 4.5a1.5 1.5 0 0 1 0-3zM.7 6h2.6v9.3H.7V6zm4.5 0h2.5v1.3h.04c.35-.66 1.2-1.36 2.46-1.36 '
        f'2.63 0 3.12 1.73 3.12 3.98v5.38h-2.6v-4.77c0-1.14-.02-2.6-1.58-2.6-1.59 0-1.83 1.24-1.83 2.52v4.85H5.2V6z" '
        f'fill="{theme.text_primary}"/>'
    )
    email_icon = (
        f'<path d="M1.5 2.5h13a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zm0 1.3l6.5 4.7 6.5-4.7" '
        f'fill="none" stroke="{theme.text_primary}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
    )

    return {
        "badge-github.svg": _build_badge(
            "bgh", "GitHub", f"@{config.username}", github_icon, theme.soft_blue, config
        ),
        "badge-linkedin.svg": _build_badge(
            "bli", "LinkedIn", config.name, linkedin_icon, theme.lavender, config
        ),
        "badge-email.svg": _build_badge(
            "bem", "Email", config.email, email_icon, theme.chart_colors[2], config
        ),
    }
