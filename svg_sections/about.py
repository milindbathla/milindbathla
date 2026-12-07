"""About section SVG generator (1000 x 540): Swinging ID card + top 4 GitHub repositories."""

from __future__ import annotations

from typing import Any

from config import ABOUT_HEIGHT, HEADSHOT_WEBP_PATH, SECTION_WIDTH, ProfileConfig
from svg_sections.common import (
    FONT_MONO,
    FONT_SANS,
    encode_webp_data_uri,
    estimate_text_width,
    fit_text_lines,
    render_backdrop_layers,
    xml_escape,
)

# Language indicator colors (harmonious, readable on dark card)
LANG_COLORS: dict[str, str] = {
    "Python": "#82B1FF",
    "TypeScript": "#64B5F6",
    "JavaScript": "#F5D76E",
    "HTML": "#F28B82",
    "Jupyter Notebook": "#B8A5F5",
    "C++": "#5CE1E6",
    "C": "#90CAF9",
}


def _truncate_px(text: str, max_px: float, font_size: float) -> str:
    clean = " ".join(text.split())
    if estimate_text_width(clean, font_size) <= max_px:
        return clean
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if estimate_text_width(clean[:mid] + "...", font_size) <= max_px:
            lo = mid
        else:
            hi = mid - 1
    prefix = clean[:lo]
    if " " in prefix:
        prefix = prefix.rsplit(" ", 1)[0]
    return prefix.rstrip(" ,;:-") + "..."


def _render_decorative_barcode(x: float, y: float, width: float, height: float, theme) -> str:
    """Render a decorative Deep Blue & Lavender barcode without any fabricated ID digits."""
    bars: list[str] = []
    # Deterministic bar-width pattern
    pattern = [2, 1, 3, 1, 2, 4, 1, 2, 1, 3, 2, 1, 1, 3, 2, 1, 4, 1, 2, 1, 2, 3, 1, 2, 1, 3, 1, 2, 2, 1, 3, 1]
    total_units = sum(pattern) + len(pattern)  # bars + 1u gaps
    unit = width / total_units
    cx = x
    for idx, w_u in enumerate(pattern):
        bw = w_u * unit
        col = theme.lavender if idx % 3 == 0 else theme.soft_blue
        op = 0.55 + (idx % 3) * 0.15
        bars.append(
            f'<rect x="{cx:.2f}" y="{y:.1f}" width="{bw:.2f}" height="{height:.1f}" '
            f'rx="0.8" fill="{col}" fill-opacity="{op:.2f}"/>'
        )
        cx += bw + unit
    return "".join(bars)


def build_about_svg(config: ProfileConfig, github_data: dict[str, Any]) -> str:
    """Build the 1000x540 About section SVG."""
    theme = config.theme
    uid = "about"
    defs_base, css_base, body_bg = render_backdrop_layers(
        SECTION_WIDTH, ABOUT_HEIGHT, uid, theme, seed=23, star_count=24, bokeh_count=6
    )

    headshot_uri = encode_webp_data_uri(HEADSHOT_WEBP_PATH)

    # Fit ID card fields safely inside width=236
    id_name_lines, id_name_size = fit_text_lines(
        config.name, max_width=232.0, start_size=21.0, min_size=13.5, max_lines=2
    )
    id_role_lines, id_role_size = fit_text_lines(
        config.id_role_line, max_width=232.0, start_size=14.0, min_size=10.5, max_lines=1
    )
    id_extra_lines, id_extra_size = fit_text_lines(
        config.extra_line, max_width=232.0, start_size=12.5, min_size=10.0, max_lines=1
    )
    id_gh_text = f"GitHub: @{config.username}"
    id_gh_lines, id_gh_size = fit_text_lines(
        id_gh_text, max_width=220.0, start_size=12.0, min_size=9.5, max_lines=1, is_mono=True
    )

    id_cx = 192.0
    id_name_svg: list[str] = []
    ny = 304.0
    for i, ln in enumerate(id_name_lines):
        id_name_svg.append(
            f'<text x="{id_cx}" y="{ny + i * (id_name_size * 1.18):.1f}" text-anchor="middle" '
            f'fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" '
            f'font-size="{id_name_size:.1f}" font-weight="700">{xml_escape(ln)}</text>'
        )
    role_y = ny + len(id_name_lines) * (id_name_size * 1.18) + 4.0
    extra_y = role_y + 20.0
    gh_y = extra_y + 24.0

    barcode_markup = _render_decorative_barcode(94.0, 444.0, 196.0, 26.0, theme)

    # Right column: up to 4 public non-fork repos
    repos = list(github_data.get("featured_repos", []))[:4]
    repo_cards: list[str] = []
    rx_start = 374.0
    ry_start = 74.0
    rw = 584.0
    rh = 95.0
    rgap = 14.0

    for idx, repo in enumerate(repos):
        cy = ry_start + idx * (rh + rgap)
        delay = 0.15 + idx * 0.12
        r_name = repo.get("name", "")
        r_lang = repo.get("language") or "Unknown"
        r_stars = int(repo.get("stars", 0))
        r_forks = int(repo.get("forks", 0))
        r_date = repo.get("updated_date") or "Unknown"
        r_desc = repo.get("description") or "No description provided."

        # Language badge width
        lang_w = max(72.0, estimate_text_width(r_lang, 11.0) + 28.0)
        lang_x = rx_start + rw - 16.0 - lang_w
        lang_col = LANG_COLORS.get(r_lang, theme.soft_blue)

        # Fit repo name so it never collides with language pill
        max_name_w = lang_x - (rx_start + 54.0) - 12.0
        name_lines, name_sz = fit_text_lines(
            r_name, max_width=max_name_w, start_size=16.5, min_size=12.0, max_lines=1
        )
        desc_fitted = _truncate_px(r_desc, max_px=rw - 72.0, font_size=12.5)

        repo_cards.append(
            f'<g class="repo-card" style="animation-delay:{delay:.2f}s">'
            f'  <rect x="{rx_start}" y="{cy}" width="{rw}" height="{rh}" rx="14" '
            f'fill="#0D1636" fill-opacity="0.86" stroke="{theme.deep_blue}" stroke-opacity="0.65" stroke-width="1.1"/>'
            f'  <rect x="{rx_start}" y="{cy + 14}" width="3" height="{rh - 28}" rx="1.5" fill="{theme.lavender}" fill-opacity="0.75"/>'
            # Repo icon badge
            f'  <rect x="{rx_start + 16}" y="{cy + 14}" width="28" height="28" rx="8" fill="#172554" stroke="{theme.soft_blue}" stroke-opacity="0.35" stroke-width="0.9"/>'
            f'  <path d="M{rx_start + 25} {cy + 21}h9a1.5 1.5 0 0 1 1.5 1.5v11a1.5 1.5 0 0 1-1.5 1.5h-9a1.5 1.5 0 0 1-1.5-1.5v-11a1.5 1.5 0 0 1 1.5-1.5zm1.5 3v7m3-7h4m-4 3h4" '
            f'fill="none" stroke="{theme.soft_blue}" stroke-width="1.35" stroke-linecap="round"/>'
            # Repo name
            f'  <text x="{rx_start + 54}" y="{cy + 33}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="{name_sz:.1f}" font-weight="700">{xml_escape(name_lines[0])}</text>'
            # Language pill
            f'  <rect x="{lang_x:.1f}" y="{cy + 16}" width="{lang_w:.1f}" height="22" rx="11" fill="#15224D" stroke="{lang_col}" stroke-opacity="0.45" stroke-width="0.9"/>'
            f'  <circle cx="{lang_x + 12:.1f}" cy="{cy + 27}" r="3.5" fill="{lang_col}"/>'
            f'  <text x="{lang_x + 21:.1f}" y="{cy + 31}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="11" font-weight="500">{xml_escape(r_lang)}</text>'
            # One-line description
            f'  <text x="{rx_start + 54}" y="{cy + 56}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="12.5">{xml_escape(desc_fitted)}</text>'
            # Stats row: stars, forks, updated date
            f'  <g transform="translate({rx_start + 54}, {cy + 77})">'
            f'    <path d="M5.5 0.5l1.55 3.14 3.46.5-2.5 2.44.59 3.45L5.5 8.4l-3.1 1.63.59-3.45-2.5-2.44 3.46-.5z" transform="translate(0, -9)" fill="none" stroke="{theme.soft_blue}" stroke-width="1.15" stroke-linejoin="round"/>'
            f'    <text x="16" y="0" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11.5">{r_stars}</text>'
            f'    <path d="M4 1.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm6 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm-3 6a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM4 4.5v1.2c0 .8.6 1.3 1.4 1.3h3.2c.8 0 1.4-.5 1.4-1.3V4.5M7 7v.5" transform="translate(56, -10.5)" fill="none" stroke="{theme.lavender}" stroke-width="1.15" stroke-linecap="round"/>'
            f'    <text x="72" y="0" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11.5">{r_forks}</text>'
            f'    <text x="{rw - 72}" y="0" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11">Updated {xml_escape(r_date)}</text>'
            f'  </g>'
            f'</g>'
        )

    if not repos:
        repo_cards.append(
            f'<rect x="{rx_start}" y="120" width="{rw}" height="120" rx="14" fill="#0D1636" fill-opacity="0.82" stroke="{theme.deep_blue}" stroke-opacity="0.6"/>'
            f'<text x="{rx_start + rw / 2}" y="185" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="14">No public non-fork repositories found.</text>'
        )

    about_defs = f"""
    {defs_base}
    <linearGradient id="{uid}-lanyardGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.deep_blue}"/>
      <stop offset="50%" stop-color="{theme.lavender}"/>
      <stop offset="100%" stop-color="{theme.deep_blue}"/>
    </linearGradient>
    <linearGradient id="{uid}-idCardGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#131E48"/>
      <stop offset="100%" stop-color="#0B122C"/>
    </linearGradient>
    <clipPath id="{uid}-headshotClip">
      <rect x="116" y="114" width="152" height="152" rx="22"/>
    </clipPath>
    <linearGradient id="{uid}-scanGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.lavender}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{theme.soft_blue}" stop-opacity="0.75"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0"/>
    </linearGradient>
    """

    about_css = f"""
    {css_base}
    @keyframes lanyardSwing {{
      0%, 100% {{ transform: rotate(-1.7deg); }}
      50% {{ transform: rotate(1.7deg); }}
    }}
    @keyframes repoIn {{
      0% {{ opacity: 0; transform: translateY(8px); }}
      100% {{ opacity: 1; transform: translateY(0px); }}
    }}
    @keyframes scanBar {{
      0%, 100% {{ transform: translateX(0px); opacity: 0.25; }}
      50% {{ transform: translateX(150px); opacity: 0.9; }}
    }}
    .id-swing {{
      transform-origin: 192px 0px;
      animation: lanyardSwing 6.4s ease-in-out infinite;
    }}
    .repo-card {{
      animation: repoIn 0.7s ease-out both;
    }}
    .barcode-scan {{
      animation: scanBar 4.5s ease-in-out infinite;
    }}
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{ABOUT_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {ABOUT_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">About {xml_escape(config.name)} and Featured Repositories</title>
  <desc>Personalised developer ID card for {xml_escape(config.name)} alongside top public GitHub repositories.</desc>
  <defs>
    {about_defs}
  </defs>
  <style>
    {about_css}
  </style>

  {body_bg}

  <!-- Left: Swinging ID Card on Lanyard -->
  <g clip-path="url(#{uid}-cardClip)">
    <g class="id-swing">
      <!-- Lanyard strap & metallic clasp -->
      <path d="M174 -8 L184 62 L200 62 L210 -8 Z" fill="url(#{uid}-lanyardGrad)" opacity="0.9"/>
      <rect x="179" y="58" width="26" height="12" rx="4" fill="#1E2F6B" stroke="{theme.lavender}" stroke-width="1"/>
      <rect x="187" y="66" width="10" height="14" rx="3" fill="{theme.soft_blue}" opacity="0.85"/>

      <!-- Card body -->
      <rect x="56" y="76" width="272" height="422" rx="18" fill="url(#{uid}-idCardGrad)" stroke="{theme.lavender}" stroke-opacity="0.48" stroke-width="1.3"/>
      <rect x="164" y="85" width="56" height="6" rx="3" fill="{theme.bg_primary}" stroke="{theme.soft_blue}" stroke-opacity="0.4" stroke-width="0.8"/>

      <!-- Headshot frame -->
      <rect x="112" y="110" width="160" height="160" rx="24" fill="#080D22" stroke="{theme.soft_blue}" stroke-opacity="0.55" stroke-width="1.4"/>
      <g clip-path="url(#{uid}-headshotClip)">
        <rect x="116" y="114" width="152" height="152" fill="#0B1330"/>
        <image href="{headshot_uri}" x="116" y="114" width="152" height="152" preserveAspectRatio="xMidYMid slice"/>
      </g>

      <!-- Identity text -->
      {"".join(id_name_svg)}
      <text x="{id_cx}" y="{role_y:.1f}" text-anchor="middle" fill="{theme.lavender}" font-family="{xml_escape(FONT_SANS)}" font-size="{id_role_size:.1f}" font-weight="600">{xml_escape(id_role_lines[0])}</text>
      <text x="{id_cx}" y="{extra_y:.1f}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="{id_extra_size:.1f}" font-weight="500">{xml_escape(id_extra_lines[0])}</text>

      <!-- GitHub handle pill -->
      <rect x="78" y="{gh_y - 16:.1f}" width="228" height="26" rx="13" fill="#0B1330" stroke="{theme.deep_blue}" stroke-width="1"/>
      <text x="{id_cx}" y="{gh_y + 1:.1f}" text-anchor="middle" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_MONO)}" font-size="{id_gh_size:.1f}" font-weight="500">{xml_escape(id_gh_lines[0])}</text>

      <!-- Decorative barcode -->
      <line x1="86" y1="428" x2="298" y2="428" stroke="{theme.deep_blue}" stroke-opacity="0.55" stroke-width="1"/>
      {barcode_markup}
      <rect class="barcode-scan" x="94" y="442" width="46" height="30" fill="url(#{uid}-scanGrad)"/>
    </g>
  </g>

  <!-- Right: Featured Public Repositories -->
  <g>
    <text x="{rx_start}" y="48" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_SANS)}" font-size="12.5" font-weight="700" letter-spacing="1.6">FEATURED PUBLIC REPOSITORIES</text>
    <text x="{rx_start + rw}" y="48" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11">Own non-fork · Stars / Forks / Updated</text>
    {"".join(repo_cards)}
  </g>
</svg>
"""
