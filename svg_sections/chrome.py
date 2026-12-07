"""Section headers, animated divider, and footer SVG generators (all 1000px wide)."""

from __future__ import annotations

from config import (
    DIVIDER_HEIGHT,
    FOOTER_HEIGHT,
    HEADER_HEIGHT,
    SECTION_WIDTH,
    ProfileConfig,
)
from svg_sections.common import (
    FONT_MONO,
    FONT_SANS,
    render_backdrop_layers,
    xml_escape,
)


def build_section_header_svg(
    uid: str,
    title_text: str,
    subtitle_text: str,
    config: ProfileConfig,
    seed: int = 5,
) -> str:
    """Build a 1000x76 matching animated section header."""
    theme = config.theme
    defs_base, css_base, body_bg = render_backdrop_layers(
        SECTION_WIDTH, HEADER_HEIGHT, uid, theme, seed=seed, star_count=10, bokeh_count=3
    )

    css = f"""
    {css_base}
    @keyframes pulseDot {{
      0%, 100% {{ transform: scale(0.92); opacity: 0.75; }}
      50% {{ transform: scale(1.18); opacity: 1; }}
    }}
    @keyframes lineSweep {{
      0% {{ transform: translateX(-180px); opacity: 0; }}
      30% {{ opacity: 0.9; }}
      70% {{ opacity: 0.9; }}
      100% {{ transform: translateX(480px); opacity: 0; }}
    }}
    .{uid}-pulse {{
      transform-box: fill-box;
      transform-origin: center;
      animation: pulseDot 3.4s ease-in-out infinite;
    }}
    .{uid}-sweep {{
      animation: lineSweep 5.5s ease-in-out infinite;
    }}
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{HEADER_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {HEADER_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">{xml_escape(title_text)}</title>
  <desc>{xml_escape(subtitle_text)}</desc>
  <defs>
    {defs_base}
    <linearGradient id="{uid}-accentLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.8"/>
      <stop offset="50%" stop-color="{theme.lavender}" stop-opacity="0.6"/>
      <stop offset="100%" stop-color="{theme.deep_blue}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="{uid}-pulseBeam" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{theme.text_primary}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>
    {css}
  </style>

  {body_bg}

  <circle class="{uid}-pulse" cx="42" cy="38" r="7" fill="{theme.lavender}" fill-opacity="0.24"/>
  <circle cx="42" cy="38" r="3.8" fill="{theme.soft_blue}"/>
  <text x="62" y="36" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="18.5" font-weight="700" letter-spacing="0.4" filter="url(#{uid}-textGlow)">{xml_escape(title_text)}</text>
  <text x="62" y="55" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="12">{xml_escape(subtitle_text)}</text>

  <g clip-path="url(#{uid}-cardClip)">
    <line x1="420" y1="38" x2="964" y2="38" stroke="url(#{uid}-accentLine)" stroke-width="1.5"/>
    <rect class="{uid}-sweep" x="420" y="37" width="110" height="2.2" rx="1" fill="url(#{uid}-pulseBeam)"/>
  </g>
</svg>
"""


def build_divider_svg(config: ProfileConfig) -> str:
    """Build a 1000x28 animated section divider."""
    theme = config.theme
    uid = "div"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{DIVIDER_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {DIVIDER_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">Section Divider</title>
  <defs>
    <linearGradient id="{uid}-line" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.deep_blue}" stop-opacity="0"/>
      <stop offset="25%" stop-color="{theme.soft_blue}" stop-opacity="0.5"/>
      <stop offset="50%" stop-color="{theme.lavender}" stop-opacity="0.75"/>
      <stop offset="75%" stop-color="{theme.soft_blue}" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="{theme.deep_blue}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="{uid}-orb" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{theme.text_primary}" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="{uid}-clip">
      <rect x="40" y="0" width="920" height="{DIVIDER_HEIGHT}"/>
    </clipPath>
  </defs>
  <style>
    @keyframes {uid}-travel {{
      0% {{ transform: translateX(-180px); opacity: 0; }}
      20% {{ opacity: 0.95; }}
      80% {{ opacity: 0.95; }}
      100% {{ transform: translateX(980px); opacity: 0; }}
    }}
    @keyframes {uid}-glow {{
      0%, 100% {{ opacity: 0.55; transform: scale(0.9); }}
      50% {{ opacity: 1; transform: scale(1.2); }}
    }}
    .{uid}-beam {{ animation: {uid}-travel 5.2s ease-in-out infinite; }}
    .{uid}-node {{ animation: {uid}-glow 3.4s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
  </style>
  <rect x="40" y="13.2" width="920" height="1.6" rx="0.8" fill="url(#{uid}-line)"/>
  <g clip-path="url(#{uid}-clip)">
    <rect class="{uid}-beam" x="40" y="12.6" width="120" height="2.8" rx="1.4" fill="url(#{uid}-orb)"/>
  </g>
  <circle class="{uid}-node" cx="500" cy="14" r="3.4" fill="{theme.lavender}"/>
  <circle cx="484" cy="14" r="1.8" fill="{theme.soft_blue}" opacity="0.7"/>
  <circle cx="516" cy="14" r="1.8" fill="{theme.soft_blue}" opacity="0.7"/>
</svg>
"""


def build_footer_svg(config: ProfileConfig, updated_date: str) -> str:
    """Build a 1000x120 animated footer SVG."""
    theme = config.theme
    uid = "footer"
    defs_base, css_base, body_bg = render_backdrop_layers(
        SECTION_WIDTH, FOOTER_HEIGHT, uid, theme, seed=91, star_count=16, bokeh_count=4
    )

    css = f"""
    {css_base}
    @keyframes {uid}-shimmer {{
      0%, 100% {{ opacity: 0.72; }}
      50% {{ opacity: 1; }}
    }}
    .{uid}-tagline {{ animation: {uid}-shimmer 5s ease-in-out infinite; }}
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{FOOTER_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {FOOTER_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">{xml_escape(config.name)} — {xml_escape(config.tagline)}</title>
  <desc>Profile footer for {xml_escape(config.name)}, {xml_escape(config.extra_line)}.</desc>
  <defs>
    {defs_base}
  </defs>
  <style>
    {css}
  </style>

  {body_bg}

  <text class="{uid}-tagline" x="500" y="48" text-anchor="middle" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="16" font-weight="600" letter-spacing="0.4" filter="url(#{uid}-textGlow)">{xml_escape(config.tagline)}</text>
  <text x="500" y="72" text-anchor="middle" fill="{theme.lavender}" font-family="{xml_escape(FONT_SANS)}" font-size="12.5" font-weight="500">{xml_escape(config.name)} · {xml_escape(config.extra_line)}</text>
  <text x="500" y="94" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10.5">Generated locally &amp; via GitHub Actions · Snapshot UTC {xml_escape(updated_date)}</text>
</svg>
"""
