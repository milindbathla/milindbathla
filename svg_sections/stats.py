"""Simplified, minimal GitHub Statistics & Analytics SVG generator (1000 x 360)."""

from __future__ import annotations

import math
from typing import Any

from config import SECTION_WIDTH, STATS_HEIGHT, ProfileConfig
from svg_sections.common import (
    FONT_MONO,
    FONT_SANS,
    render_minimal_surface,
    xml_escape,
)


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _render_contrib_chart(
    x: float,
    y: float,
    w: float,
    h: float,
    chart_data: dict[str, Any],
    theme,
) -> str:
    available = bool(chart_data.get("available"))
    series = chart_data.get("series") or []
    period_label = chart_data.get("period_label") or ""

    parts: list[str] = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{theme.bg_card}" stroke="{theme.border_subtle}" stroke-width="1"/>',
        f'<text x="{x + 16}" y="{y + 24}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="13" font-weight="600">Contribution Activity (30d)</text>',
        f'<text x="{x + 16}" y="{y + 40}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">{xml_escape(period_label)}</text>',
    ]

    if not available or not series:
        parts.append(
            f'<text x="{x + w / 2}" y="{y + 115}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="12">Contribution calendar unavailable without GitHub token.</text>'
        )
        return "".join(parts)

    counts = [int(pt["count"]) for pt in series]
    dates = [str(pt["date"]) for pt in series]
    parts.append(
        f'<text x="{x + w - 16}" y="{y + 24}" text-anchor="end" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_MONO)}" font-size="11">30d: {sum(counts)} · Peak: {max(counts)}</text>'
    )

    px0, px1 = x + 42.0, x + w - 18.0
    py0, py1 = y + 58.0, y + h - 30.0
    pw, ph = px1 - px0, py1 - py0

    max_val = max(counts) if counts else 0
    y_max = max(4, int(math.ceil(max_val * 1.15)))
    if y_max > 10:
        step = max(2, int(math.ceil(y_max / 4 / 2) * 2))
        y_max = step * 4

    for frac in (0.0, 0.5, 1.0):
        gy = py1 - frac * ph
        val_lbl = int(round(frac * y_max))
        parts.append(
            f'<line x1="{px0}" y1="{gy:.1f}" x2="{px1}" y2="{gy:.1f}" stroke="{theme.border_subtle}" stroke-dasharray="2 3"/>'
            f'<text x="{px0 - 8}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="9.5">{val_lbl}</text>'
        )

    n = len(counts)
    coords = [
        (px0 + (i / max(1, n - 1)) * pw, py1 - (c / max(1, y_max)) * ph)
        for i, c in enumerate(counts)
    ]
    line_d = " ".join(f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy) in enumerate(coords))
    area_d = (
        f"M{coords[0][0]:.1f},{py1:.1f} "
        + " ".join(f"L{cx:.1f},{cy:.1f}" for cx, cy in coords)
        + f" L{coords[-1][0]:.1f},{py1:.1f} Z"
    )

    parts.append(f'<path class="chart-area" d="{area_d}" fill="url(#stats-areaBlue)"/>')
    parts.append(
        f'<path class="chart-line" d="{line_d}" pathLength="1000" fill="none" stroke="{theme.soft_blue}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    for i, ((cx, cy), c) in enumerate(zip(coords, counts)):
        if c > 0 or i == len(coords) - 1:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="2.2" fill="{theme.soft_blue}"/>')

    mid_i = len(dates) // 2
    for idx_lbl, anchor in ((0, "start"), (mid_i, "middle"), (len(dates) - 1, "end")):
        lx = px0 + (idx_lbl / max(1, n - 1)) * pw
        parts.append(
            f'<text x="{lx:.1f}" y="{py1 + 15}" text-anchor="{anchor}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="9.5">{xml_escape(dates[idx_lbl][5:])}</text>'
        )
    return "".join(parts)


def _render_language_card(
    x: float,
    y: float,
    w: float,
    h: float,
    langs: list[dict[str, Any]],
    theme,
) -> str:
    total_bytes = sum(int(item["bytes"]) for item in langs)
    parts: list[str] = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{theme.bg_card}" stroke="{theme.border_subtle}" stroke-width="1"/>',
        f'<text x="{x + 16}" y="{y + 24}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="13" font-weight="600">Language Distribution</text>',
        f'<text x="{x + w - 16}" y="{y + 24}" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">By bytes ({_format_bytes(total_bytes)})</text>',
    ]

    if total_bytes == 0:
        parts.append(
            f'<text x="{x + w / 2}" y="{y + 115}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="12">No language byte data available.</text>'
        )
        return "".join(parts)

    top3 = langs[:3]
    rest = langs[3:]
    buckets: list[dict[str, Any]] = []
    for item in top3:
        buckets.append({
            "name": item["name"],
            "bytes": int(item["bytes"]),
            "pct": (int(item["bytes"]) / total_bytes) * 100.0,
        })
    if rest:
        other_b = sum(int(r["bytes"]) for r in rest)
        buckets.append({
            "name": f"Other ({len(rest)} languages)",
            "bytes": other_b,
            "pct": (other_b / total_bytes) * 100.0,
        })

    bar_x = x + 16.0
    bar_y = y + 44.0
    bar_w = w - 32.0
    bar_h = 10.0

    # Stacked horizontal bar clipped cleanly
    parts.append(
        f'<clipPath id="stats-langBarClip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>'
    )
    parts.append('<g clip-path="url(#stats-langBarClip)">')
    cx = bar_x
    for idx, b in enumerate(buckets):
        seg_w = max(2.0, (b["pct"] / 100.0) * bar_w)
        col = theme.chart_colors[idx % len(theme.chart_colors)]
        parts.append(
            f'<rect x="{cx:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{col}"/>'
        )
        cx += seg_w
    parts.append("</g>")

    # Compact tabular rows
    row_y = y + 78.0
    for idx, b in enumerate(buckets):
        ry = row_y + idx * 32.0
        col = theme.chart_colors[idx % len(theme.chart_colors)]
        parts.append(
            f'<rect x="{bar_x}" y="{ry - 9}" width="8" height="8" rx="2" fill="{col}"/>'
            f'<text x="{bar_x + 16}" y="{ry - 1}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="12" font-weight="500">{xml_escape(b["name"])}</text>'
            f'<text x="{x + w - 16}" y="{ry - 1}" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11">{b["pct"]:.1f}% · {_format_bytes(b["bytes"])}</text>'
        )
        if idx < len(buckets) - 1:
            parts.append(
                f'<line x1="{bar_x}" y1="{ry + 11}" x2="{x + w - 16}" y2="{ry + 11}" stroke="{theme.border_subtle}" stroke-opacity="0.55"/>'
            )

    return "".join(parts)


def build_stats_svg(config: ProfileConfig, github_data: dict[str, Any]) -> str:
    """Build the simplified 1000x360 GitHub Statistics SVG."""
    theme = config.theme
    uid = "stats"
    defs_base, surface_bg = render_minimal_surface(SECTION_WIDTH, STATS_HEIGHT, uid, theme)

    st = github_data["stats"]
    charts = github_data["charts"]
    langs = charts.get("languages_by_bytes") or []
    total_bytes = sum(int(item["bytes"]) for item in langs)
    hist_count = int(github_data.get("history_snapshots_count") or 1)
    updated_date = github_data.get("date_utc", "")

    contrib_val = (
        f"{st['contributions_last_year']:,}"
        if st["contributions_last_year"] is not None
        else "N/A"
    )
    contrib_sub = "Last 365 days" if st["contributions_last_year"] is not None else "Token unavailable"

    summary_items = [
        ("Contributions (1Y)", contrib_val, contrib_sub, theme.soft_blue),
        (
            "Public Repositories",
            f"{st['public_repos_total']:,}",
            f"{st['own_public_repos']} own non-fork",
            theme.lavender,
        ),
        (
            "Tracked Codebase",
            _format_bytes(total_bytes),
            "Across own public repos",
            theme.chart_colors[2],
        ),
    ]
    if int(st.get("total_stars", 0)) > 0:
        summary_items.append(
            ("Total Stars", f"{st['total_stars']:,}", "Own public repos", theme.soft_blue)
        )

    n_cards = len(summary_items)
    gap = 14.0
    pad_x = 24.0
    card_w = (SECTION_WIDTH - 2 * pad_x - (n_cards - 1) * gap) / n_cards
    cards_svg: list[str] = []
    for idx, (lbl, val, sub, accent) in enumerate(summary_items):
        cx = pad_x + idx * (card_w + gap)
        cards_svg.append(
            f'<rect x="{cx:.1f}" y="22" width="{card_w:.1f}" height="74" rx="8" fill="{theme.bg_card}" stroke="{theme.border_subtle}" stroke-width="1"/>'
            f'<text x="{cx + 16:.1f}" y="43" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="11.5" font-weight="500">{xml_escape(lbl)}</text>'
            f'<text x="{cx + 16:.1f}" y="70" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="22" font-weight="700">{xml_escape(val)}</text>'
            f'<text x="{cx + card_w - 16:.1f}" y="70" text-anchor="end" fill="{accent}" font-family="{xml_escape(FONT_MONO)}" font-size="10.5">{xml_escape(sub)}</text>'
        )

    contrib_svg = _render_contrib_chart(24.0, 110.0, 502.0, 212.0, charts["daily_contributions_30d"], theme)
    lang_svg = _render_language_card(540.0, 110.0, 436.0, 212.0, langs, theme)

    defs = f"""
    {defs_base}
    <linearGradient id="stats-areaBlue" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{theme.soft_blue}" stop-opacity="0.0"/>
    </linearGradient>
    """
    css = """
    @keyframes lineDraw {
      0% { stroke-dashoffset: 1000; }
      100% { stroke-dashoffset: 0; }
    }
    .chart-line {
      stroke-dasharray: 1000;
      stroke-dashoffset: 1000;
      animation: lineDraw 1.5s ease-out forwards;
    }
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{STATS_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {STATS_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">GitHub Statistics for @{xml_escape(config.username)}</title>
  <desc>Contribution activity, public repository counts, and programming language distribution for @{xml_escape(config.username)}.</desc>
  <defs>
    {defs}
  </defs>
  <style>
    {css}
  </style>

  {surface_bg}

  {"".join(cards_svg)}
  {contrib_svg}
  {lang_svg}

  <text x="24" y="343" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">Updated UTC {xml_escape(updated_date)} · {hist_count} historical snapshot(s) archived</text>
</svg>
"""
