"""Shared SVG helpers: XML escaping, text fitting, character tspans, and Deep Blue/Lavender backdrop."""

from __future__ import annotations

import base64
import html
import math
from pathlib import Path
from typing import Iterable

from config import ThemePalette

FONT_SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'
FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace'


def xml_escape(value: object) -> str:
    """Escape XML special characters (&, <, >, \", ')."""
    return html.escape(str(value), quote=True).replace("&#x27;", "&apos;")


def encode_webp_data_uri(path: Path) -> str:
    """Encode a WebP file as an inline base64 data URI."""
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/webp;base64,{b64}"


def estimate_text_width(text: str, font_size: float, is_mono: bool = False) -> float:
    """Conservative glyph-width estimator for sans-serif and monospace system fonts."""
    if is_mono:
        return len(text) * font_size * 0.62
    total = 0.0
    for ch in text:
        if ch in "ilI1.,!|:'` ":
            total += font_size * 0.30
        elif ch in "mwMW@#%&":
            total += font_size * 0.86
        elif ch.isupper():
            total += font_size * 0.66
        else:
            total += font_size * 0.54
    return total


def fit_text_lines(
    text: str,
    max_width: float,
    start_size: float,
    min_size: float = 12.0,
    max_lines: int = 2,
    is_mono: bool = False,
) -> tuple[list[str], float]:
    """Automatically wrap and/or scale font size so text never exceeds max_width or max_lines."""
    clean = " ".join(text.split())
    if not clean:
        return [""], start_size

    # First check if it fits on a single line near start_size
    if estimate_text_width(clean, start_size, is_mono) <= max_width:
        return [clean], start_size

    # Try wrapping at word boundaries while stepping down font size if needed
    size = start_size
    while size >= min_size:
        words = clean.split(" ")
        lines: list[str] = []
        current = ""
        too_wide_word = False
        for w in words:
            if estimate_text_width(w, size, is_mono) > max_width:
                too_wide_word = True
                break
            candidate = f"{current} {w}".strip()
            if estimate_text_width(candidate, size, is_mono) <= max_width:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = w
        if not too_wide_word:
            if current:
                lines.append(current)
            if len(lines) <= max_lines:
                return lines, round(size, 1)
        size -= 1.0

    # Last resort: split evenly across max_lines at min_size
    words = clean.split(" ")
    if max_lines == 1 or len(words) <= 1:
        # Shrink further to fit single line
        est = estimate_text_width(clean, min_size, is_mono)
        adj = max(9.0, min_size * (max_width / max(est, 1.0)) * 0.96)
        return [clean], round(adj, 1)

    lines = []
    chunk = max(1, math.ceil(len(words) / max_lines))
    for i in range(0, len(words), chunk):
        lines.append(" ".join(words[i : i + chunk]))
    lines = lines[:max_lines]
    widest = max(estimate_text_width(ln, min_size, is_mono) for ln in lines)
    adj = min_size if widest <= max_width else max(9.0, min_size * (max_width / widest) * 0.96)
    return lines, round(adj, 1)


def render_char_tspans(
    text: str,
    start_delay: float,
    step_delay: float,
    cls: str = "type-char",
) -> str:
    """Emit one <tspan> per character with staggered CSS animation delay."""
    parts: list[str] = []
    for idx, ch in enumerate(text):
        delay = start_delay + idx * step_delay
        esc = xml_escape(ch)
        parts.append(
            f'<tspan class="{cls}" style="animation-delay:{delay:.2f}s">{esc}</tspan>'
        )
    return "".join(parts)


def render_backdrop_defs(uid: str, theme: ThemePalette) -> str:
    """Common gradients, filters, and dot-grid pattern for a cohesive Deep Blue & Lavender aesthetic."""
    return f"""
    <linearGradient id="{uid}-bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{theme.bg_primary}"/>
      <stop offset="55%" stop-color="#0B132E"/>
      <stop offset="100%" stop-color="{theme.bg_secondary}"/>
    </linearGradient>
    <linearGradient id="{uid}-borderGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.45"/>
      <stop offset="50%" stop-color="{theme.lavender}" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="{theme.deep_blue}" stop-opacity="0.55"/>
    </linearGradient>
    <radialGradient id="{uid}-auroraBlue" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{theme.deep_blue}" stop-opacity="0.42"/>
      <stop offset="55%" stop-color="{theme.soft_blue}" stop-opacity="0.12"/>
      <stop offset="100%" stop-color="{theme.deep_blue}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="{uid}-auroraLav" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{theme.lavender}" stop-opacity="0.28"/>
      <stop offset="60%" stop-color="{theme.deep_blue}" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="{uid}-bokehSoft" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.22"/>
      <stop offset="70%" stop-color="{theme.lavender}" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="{theme.lavender}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="{uid}-dotGrid" width="22" height="22" patternUnits="userSpaceOnUse">
      <circle cx="11" cy="11" r="0.85" fill="{theme.soft_blue}" fill-opacity="0.16"/>
    </pattern>
    <filter id="{uid}-textGlow" x="-15%" y="-25%" width="130%" height="150%">
      <feGaussianBlur stdDeviation="3.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <filter id="{uid}-softGlow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="{uid}-cardClip">
      <rect x="1" y="1" width="{{W_MINUS_2}}" height="{{H_MINUS_2}}" rx="18"/>
    </clipPath>
    """


def render_backdrop_layers(
    width: int,
    height: int,
    uid: str,
    theme: ThemePalette,
    seed: int = 1,
    star_count: int = 24,
    bokeh_count: int = 7,
) -> tuple[str, str, str]:
    """Return (defs_markup, css_markup, body_layers_markup) for a Deep Blue & Lavender card."""
    defs = (
        render_backdrop_defs(uid, theme)
        .replace("{W_MINUS_2}", str(width - 2))
        .replace("{H_MINUS_2}", str(height - 2))
    )

    css = f"""
    @keyframes {uid}-auroraA {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(24px, -14px) scale(1.06); }}
    }}
    @keyframes {uid}-auroraB {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(-22px, 16px) scale(1.08); }}
    }}
    @keyframes {uid}-twinkle {{
      0%, 100% {{ opacity: 0.22; transform: scale(0.85); }}
      50% {{ opacity: 0.88; transform: scale(1.18); }}
    }}
    @keyframes {uid}-bokehFloat {{
      0%, 100% {{ transform: translateY(0px); opacity: 0.35; }}
      50% {{ transform: translateY(-8px); opacity: 0.65; }}
    }}
    .{uid}-aurora-a {{ animation: {uid}-auroraA 16s ease-in-out infinite; transform-origin: center; }}
    .{uid}-aurora-b {{ animation: {uid}-auroraB 19s ease-in-out infinite; transform-origin: center; }}
    .{uid}-star {{ animation: {uid}-twinkle 4.2s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
    .{uid}-bokeh {{ animation: {uid}-bokehFloat 11s ease-in-out infinite; }}
    """

    # Deterministic pseudo-random stars & bokeh so builds are stable
    stars_svg: list[str] = []
    for i in range(star_count):
        s1 = ((i + 1) * 9301 + seed * 49297 + 233280) % 233280
        s2 = ((i + 7) * 7621 + seed * 31337 + 123457) % 233280
        sx = 28 + (s1 / 233280.0) * (width - 56)
        sy = 20 + (s2 / 233280.0) * (height - 40)
        sr = 0.8 + ((i * 3 + seed) % 5) * 0.28
        delay = round(((i * 0.47 + seed * 0.3) % 4.0), 2)
        col = theme.lavender if i % 3 == 0 else (theme.soft_blue if i % 2 == 0 else theme.text_primary)
        stars_svg.append(
            f'<circle class="{uid}-star" cx="{sx:.1f}" cy="{sy:.1f}" r="{sr:.2f}" '
            f'fill="{col}" style="animation-delay:{delay}s"/>'
        )

    bokeh_svg: list[str] = []
    for i in range(bokeh_count):
        b1 = ((i + 3) * 14231 + seed * 19181) % 100000
        b2 = ((i + 5) * 21317 + seed * 11717) % 100000
        bx = 40 + (b1 / 100000.0) * (width - 80)
        by = 30 + (b2 / 100000.0) * (height - 60)
        br = 18 + (i % 4) * 10
        delay = round((i * 1.3) % 7.0, 2)
        bokeh_svg.append(
            f'<circle class="{uid}-bokeh" cx="{bx:.1f}" cy="{by:.1f}" r="{br}" '
            f'fill="url(#{uid}-bokehSoft)" style="animation-delay:{delay}s"/>'
        )

    ax1 = round(width * 0.22, 1)
    ay1 = round(height * 0.24, 1)
    ax2 = round(width * 0.80, 1)
    ay2 = round(height * 0.72, 1)

    body = f"""
    <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#{uid}-bgGrad)"/>
    <g clip-path="url(#{uid}-cardClip)">
      <ellipse class="{uid}-aurora-a" cx="{ax1}" cy="{ay1}" rx="{round(width * 0.38)}" ry="{round(height * 0.52)}" fill="url(#{uid}-auroraBlue)"/>
      <ellipse class="{uid}-aurora-b" cx="{ax2}" cy="{ay2}" rx="{round(width * 0.34)}" ry="{round(height * 0.48)}" fill="url(#{uid}-auroraLav)"/>
      <rect x="0" y="0" width="{width}" height="{height}" fill="url(#{uid}-dotGrid)"/>
      {"".join(bokeh_svg)}
      {"".join(stars_svg)}
    </g>
    <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="none" stroke="url(#{uid}-borderGrad)" stroke-width="1.25"/>
    """
    return defs, css, body
