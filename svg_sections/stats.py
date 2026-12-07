"""GitHub Stats & Analytics dashboard SVG generator (1000 x 680)."""

from __future__ import annotations

import math
from typing import Any

from config import SECTION_WIDTH, STATS_HEIGHT, ProfileConfig
from svg_sections.common import (
    FONT_MONO,
    FONT_SANS,
    render_backdrop_layers,
    xml_escape,
)


def _format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _format_number(val: int | None) -> str:
    if val is None:
        return "N/A"
    if val >= 10000:
        return f"{val / 1000:.1f}k"
    return f"{val:,}"


def _render_line_chart(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    chart_data: dict[str, Any],
    stroke_col: str,
    grad_id: str,
    summary_fn,
    theme,
    anim_delay: float = 0.2,
) -> str:
    available = bool(chart_data.get("available"))
    series = chart_data.get("series") or []
    period_label = chart_data.get("period_label") or ""

    parts: list[str] = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#0D1636" fill-opacity="0.86" stroke="{theme.deep_blue}" stroke-opacity="0.65" stroke-width="1.1"/>',
        f'<text x="{x + 18}" y="{y + 28}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="14" font-weight="700">{xml_escape(title)}</text>',
        f'<text x="{x + 18}" y="{y + 45}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10.5">{xml_escape(period_label)}</text>',
    ]

    if not available or not series:
        parts.append(
            f'<rect x="{x + 20}" y="{y + 66}" width="{w - 40}" height="{h - 88}" rx="10" fill="#091028" stroke="{theme.deep_blue}" stroke-opacity="0.45" stroke-dasharray="4 4"/>'
            f'<text x="{x + w / 2}" y="{y + 132}" text-anchor="middle" fill="{theme.lavender}" font-family="{xml_escape(FONT_SANS)}" font-size="13" font-weight="600">Historical data unavailable</text>'
            f'<text x="{x + w / 2}" y="{y + 154}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="11.5">{xml_escape(period_label or "Requires GitHub GraphQL token")}</text>'
        )
        return "".join(parts)

    counts = [int(pt["count"]) for pt in series]
    dates = [str(pt["date"]) for pt in series]
    summary_txt = summary_fn(counts)
    parts.append(
        f'<text x="{x + w - 18}" y="{y + 28}" text-anchor="end" fill="{stroke_col}" font-family="{xml_escape(FONT_MONO)}" font-size="11.5" font-weight="600">{xml_escape(summary_txt)}</text>'
    )

    px0 = x + 46.0
    px1 = x + w - 20.0
    py0 = y + 66.0
    py1 = y + h - 34.0
    pw = px1 - px0
    ph = py1 - py0

    max_val = max(counts) if counts else 0
    y_max = max(4, int(math.ceil(max_val * 1.15)))
    # Round y_max nicely
    if y_max > 10:
        step = max(2, int(math.ceil(y_max / 4 / 2) * 2))
        y_max = step * 4

    # Horizontal gridlines (0, 50%, 100%)
    for frac in (0.0, 0.5, 1.0):
        gy = py1 - frac * ph
        val_lbl = int(round(frac * y_max))
        parts.append(
            f'<line x1="{px0}" y1="{gy:.1f}" x2="{px1}" y2="{gy:.1f}" stroke="{theme.deep_blue}" stroke-opacity="0.45" stroke-dasharray="3 4"/>'
            f'<text x="{px0 - 8}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">{val_lbl}</text>'
        )

    n = len(counts)
    coords: list[tuple[float, float]] = []
    for i, c in enumerate(counts):
        cx = px0 + (i / max(1, n - 1)) * pw
        cy = py1 - (c / max(1, y_max)) * ph
        coords.append((cx, cy))

    line_d = " ".join(
        f"{'M' if i == 0 else 'L'}{cx:.1f},{cy:.1f}" for i, (cx, cy) in enumerate(coords)
    )
    area_d = f"M{coords[0][0]:.1f},{py1:.1f} " + " ".join(
        f"L{cx:.1f},{cy:.1f}" for cx, cy in coords
    ) + f" L{coords[-1][0]:.1f},{py1:.1f} Z"

    parts.append(f'<path class="chart-area" d="{area_d}" fill="url(#{grad_id})" style="animation-delay:{anim_delay + 0.5:.2f}s"/>')
    parts.append(
        f'<path class="chart-line" d="{line_d}" pathLength="1000" fill="none" stroke="{stroke_col}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="animation-delay:{anim_delay:.2f}s"/>'
    )

    # Highlight non-zero points / last point cleanly
    for i, ((cx, cy), c) in enumerate(zip(coords, counts)):
        if c > 0 or i == len(coords) - 1:
            r = 3.2 if i == len(coords) - 1 else 2.2
            parts.append(
                f'<circle class="chart-dot" cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{stroke_col}" style="animation-delay:{anim_delay + 0.7:.2f}s"/>'
            )

    # X-axis labels: start, mid, end
    if dates:
        mid_i = len(dates) // 2
        for idx_lbl, anchor in ((0, "start"), (mid_i, "middle"), (len(dates) - 1, "end")):
            lx = px0 + (idx_lbl / max(1, n - 1)) * pw
            parts.append(
                f'<text x="{lx:.1f}" y="{py1 + 17}" text-anchor="{anchor}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">{xml_escape(dates[idx_lbl][5:])}</text>'
            )

    return "".join(parts)


def _render_donut_card(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    slices: list[dict[str, Any]],
    center_value: str,
    center_label: str,
    empty_message: tuple[str, str] | None,
    theme,
) -> str:
    parts: list[str] = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#0D1636" fill-opacity="0.86" stroke="{theme.deep_blue}" stroke-opacity="0.65" stroke-width="1.1"/>',
        f'<text x="{x + 18}" y="{y + 28}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="14" font-weight="700">{xml_escape(title)}</text>',
        f'<text x="{x + w - 18}" y="{y + 28}" text-anchor="end" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10.5">{xml_escape(subtitle)}</text>',
    ]

    cx = x + 98.0
    cy = y + 132.0
    radius = 56.0
    stroke_w = 18.0

    # Base muted track
    parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="none" stroke="#162452" stroke-width="{stroke_w}"/>'
    )

    if empty_message is not None or not slices:
        msg1, msg2 = empty_message or ("No data available yet.", "")
        parts.append(
            f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="22" font-weight="700">{xml_escape(center_value)}</text>'
            f'<text x="{cx}" y="{cy + 21}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">{xml_escape(center_label)}</text>'
            f'<rect x="{x + 188}" y="{y + 72}" width="{w - 208}" height="114" rx="10" fill="#091028" stroke="{theme.deep_blue}" stroke-opacity="0.5" stroke-dasharray="4 4"/>'
            f'<text x="{x + 188 + (w - 208) / 2}" y="{y + 122}" text-anchor="middle" fill="{theme.lavender}" font-family="{xml_escape(FONT_SANS)}" font-size="12.5" font-weight="600">{xml_escape(msg1)}</text>'
            f'<text x="{x + 188 + (w - 208) / 2}" y="{y + 144}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="11">{xml_escape(msg2)}</text>'
        )
        return "".join(parts)

    # 3 colour-blind-safe chart colours
    colors = theme.chart_colors
    cum_pct = 0.0
    legend_y = y + 82.0
    lx = x + 190.0

    for idx, sl in enumerate(slices[:3]):
        pct = float(sl["pct"])
        col = colors[idx % len(colors)]
        delay = 0.25 + idx * 0.18
        # Small visual gap between slices if >1 slice
        vis_pct = max(0.4, pct - (0.6 if len(slices) > 1 else 0.0))
        parts.append(
            f'<circle class="donut-seg" cx="{cx}" cy="{cy}" r="{radius}" pathLength="100" '
            f'fill="none" stroke="{col}" stroke-width="{stroke_w}" stroke-linecap="butt" '
            f'stroke-dashoffset="{-cum_pct:.2f}" '
            f'transform="rotate(-90 {cx} {cy})" '
            f'style="--target-dash:{vis_pct:.2f} 100;animation-delay:{delay:.2f}s"/>'
        )
        cum_pct += pct

        ly = legend_y + idx * 44.0
        parts.append(
            f'<rect x="{lx}" y="{ly}" width="10" height="28" rx="3" fill="{col}"/>'
            f'<text x="{lx + 18}" y="{ly + 12}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="12.5" font-weight="600">{xml_escape(sl["label"])}</text>'
            f'<text x="{lx + 18}" y="{ly + 27}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11">{xml_escape(sl["detail"])}</text>'
        )

    parts.append(
        f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="18" font-weight="700">{xml_escape(center_value)}</text>'
        f'<text x="{cx}" y="{cy + 20}" text-anchor="middle" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="10">{xml_escape(center_label)}</text>'
    )
    return "".join(parts)


def build_stats_svg(config: ProfileConfig, github_data: dict[str, Any]) -> str:
    """Build the 1000x680 animated GitHub Stats SVG."""
    theme = config.theme
    uid = "stats"
    defs_base, css_base, body_bg = render_backdrop_layers(
        SECTION_WIDTH, STATS_HEIGHT, uid, theme, seed=37, star_count=28, bokeh_count=7
    )

    st = github_data["stats"]
    charts = github_data["charts"]

    # 5 Statistics Tiles
    tiles = [
        ("Total Stars", _format_number(st["total_stars"]), "Own public repos", theme.soft_blue),
        ("Total Forks", _format_number(st["total_forks"]), "Own public repos", theme.lavender),
        ("Followers", _format_number(st["followers"]), "GitHub profile", theme.chart_colors[2]),
        (
            "Contributions (1Y)",
            _format_number(st["contributions_last_year"]),
            "Last 365 days" if st["contributions_last_year"] is not None else "Token unavailable",
            theme.soft_blue,
        ),
        (
            "Public Repos",
            _format_number(st["public_repos_total"]),
            f"{st['own_public_repos']} own non-fork",
            theme.lavender,
        ),
    ]

    tiles_svg: list[str] = []
    tx0, ty0, tw, th, tgap = 36.0, 28.0, 174.0, 102.0, 14.5
    for idx, (label, val, sub, accent) in enumerate(tiles):
        tx = tx0 + idx * (tw + tgap)
        delay = 0.08 + idx * 0.08
        tiles_svg.append(
            f'<g class="stat-tile" style="animation-delay:{delay:.2f}s">'
            f'  <rect x="{tx:.1f}" y="{ty0}" width="{tw}" height="{th}" rx="14" fill="#0D1636" fill-opacity="0.88" stroke="{theme.deep_blue}" stroke-opacity="0.7" stroke-width="1.1"/>'
            f'  <rect x="{tx + 16:.1f}" y="{ty0}" width="{tw - 32}" height="3" rx="1.5" fill="{accent}" fill-opacity="0.85"/>'
            f'  <text x="{tx + 16:.1f}" y="{ty0 + 27}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="11.5" font-weight="600">{xml_escape(label)}</text>'
            f'  <text x="{tx + 16:.1f}" y="{ty0 + 64}" fill="{theme.text_primary}" font-family="{xml_escape(FONT_SANS)}" font-size="28" font-weight="700" filter="url(#{uid}-textGlow)">{xml_escape(val)}</text>'
            f'  <text x="{tx + 16:.1f}" y="{ty0 + 86}" fill="{accent}" font-family="{xml_escape(FONT_MONO)}" font-size="10.5">{xml_escape(sub)}</text>'
            f'</g>'
        )

    # Line Charts (30 days)
    contrib_chart = _render_line_chart(
        36.0,
        148.0,
        456.0,
        244.0,
        "Daily GitHub Contributions (30d)",
        charts["daily_contributions_30d"],
        theme.soft_blue,
        f"{uid}-areaBlue",
        lambda c: f"30d: {sum(c)} · Peak: {max(c)}",
        theme,
        anim_delay=0.2,
    )
    forks_chart = _render_line_chart(
        508.0,
        148.0,
        456.0,
        244.0,
        "Cumulative Forks (30d)",
        charts["cumulative_forks_30d"],
        theme.lavender,
        f"{uid}-areaLav",
        lambda c: f"Start: {c[0]} -> Now: {c[-1]}",
        theme,
        anim_delay=0.35,
    )

    # Donut 1: Languages by Bytes of Code (3 colour-blind-safe slices: Top 2 + Other)
    langs = charts.get("languages_by_bytes") or []
    total_bytes = sum(int(item["bytes"]) for item in langs)
    lang_slices: list[dict[str, Any]] = []
    if total_bytes > 0:
        top2 = langs[:2]
        rest = langs[2:]
        for item in top2:
            pct = (item["bytes"] / total_bytes) * 100.0
            lang_slices.append({
                "label": item["name"],
                "pct": pct,
                "detail": f"{pct:.1f}% · {_format_bytes(item['bytes'])}",
            })
        if rest:
            other_bytes = sum(int(item["bytes"]) for item in rest)
            pct = (other_bytes / total_bytes) * 100.0
            other_names = rest[0]["name"]
            if len(rest) > 1:
                other_names += f" +{len(rest) - 1}"
            lang_slices.append({
                "label": f"Other ({other_names})",
                "pct": pct,
                "detail": f"{pct:.1f}% · {_format_bytes(other_bytes)}",
            })

    lang_donut = _render_donut_card(
        36.0,
        410.0,
        456.0,
        240.0,
        "Languages by Bytes of Code",
        "Own public repos",
        lang_slices,
        _format_bytes(total_bytes) if total_bytes > 0 else "0 B",
        "Total Code",
        ("No language byte data available.", "") if total_bytes == 0 else None,
        theme,
    )

    # Donut 2: Stars Distributed Across Repositories
    star_repos = charts.get("stars_by_repo") or []
    total_stars = sum(int(item["stars"]) for item in star_repos)
    star_slices: list[dict[str, Any]] = []
    if total_stars > 0:
        top2_s = star_repos[:2]
        rest_s = star_repos[2:]
        for item in top2_s:
            pct = (item["stars"] / total_stars) * 100.0
            star_slices.append({
                "label": item["name"],
                "pct": pct,
                "detail": f"{pct:.1f}% · {item['stars']} stars",
            })
        if rest_s:
            other_stars = sum(int(item["stars"]) for item in rest_s)
            pct = (other_stars / total_stars) * 100.0
            star_slices.append({
                "label": f"Other ({len(rest_s)} repos)",
                "pct": pct,
                "detail": f"{pct:.1f}% · {other_stars} stars",
            })

    stars_donut = _render_donut_card(
        508.0,
        410.0,
        456.0,
        240.0,
        "Stars Across Repositories",
        "Own public repos",
        star_slices,
        str(total_stars),
        "Total Stars",
        (
            f"0 stars across {st['own_public_repos']} own public repos",
            "No starred repositories recorded yet.",
        )
        if total_stars == 0
        else None,
        theme,
    )

    stats_defs = f"""
    {defs_base}
    <linearGradient id="{uid}-areaBlue" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="{theme.soft_blue}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="{uid}-areaLav" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{theme.lavender}" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0.0"/>
    </linearGradient>
    """

    stats_css = f"""
    {css_base}
    @keyframes tileRise {{
      0% {{ opacity: 0.92; transform: translateY(4px); }}
      100% {{ opacity: 1; transform: translateY(0px); }}
    }}
    @keyframes lineDraw {{
      0% {{ stroke-dashoffset: 1000; }}
      100% {{ stroke-dashoffset: 0; }}
    }}
    @keyframes areaFade {{
      0% {{ opacity: 0.45; }}
      100% {{ opacity: 1; }}
    }}
    @keyframes donutDraw {{
      0% {{ stroke-dasharray: 0 100; opacity: 0.25; }}
      100% {{ stroke-dasharray: var(--target-dash); opacity: 1; }}
    }}
    .stat-tile {{
      animation: tileRise 0.6s ease-out both;
    }}
    .chart-line {{
      stroke-dasharray: 1000;
      stroke-dashoffset: 1000;
      animation: lineDraw 1.8s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    .chart-area {{
      opacity: 0.45;
      animation: areaFade 0.9s ease-out both;
    }}
    .chart-dot {{
      opacity: 0.55;
      animation: areaFade 0.5s ease-out both;
    }}
    .donut-seg {{
      animation: donutDraw 1.4s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{STATS_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {STATS_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">GitHub Statistics and Analytics for @{xml_escape(config.username)}</title>
  <desc>Real GitHub statistics tiles, 30-day daily contribution and cumulative fork line charts, language byte breakdown, and repository star distribution.</desc>
  <defs>
    {stats_defs}
  </defs>
  <style>
    {stats_css}
  </style>

  {body_bg}

  {"".join(tiles_svg)}
  {contrib_chart}
  {forks_chart}
  {lang_donut}
  {stars_donut}
</svg>
"""
