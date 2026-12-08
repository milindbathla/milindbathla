"""Shared SVG helpers: XML escaping, text fitting, character tspans, and minimal dark-navy surface."""

from __future__ import annotations

import base64
import html
import math
from pathlib import Path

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

    if estimate_text_width(clean, start_size, is_mono) <= max_width:
        return [clean], start_size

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

    words = clean.split(" ")
    if max_lines == 1 or len(words) <= 1:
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


def render_minimal_surface(
    width: int,
    height: int,
    uid: str,
    theme: ThemePalette,
) -> tuple[str, str]:
    """Return (defs_markup, surface_rect_markup) for a clean GitHub-aligned dark-navy card."""
    defs = f"""
    <linearGradient id="{uid}-bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{theme.bg_primary}"/>
      <stop offset="100%" stop-color="{theme.bg_secondary}"/>
    </linearGradient>
    <clipPath id="{uid}-cardClip">
      <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="10"/>
    </clipPath>
    """
    surface = f"""
    <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="10" fill="url(#{uid}-bgGrad)" stroke="{theme.border_subtle}" stroke-width="1"/>
    """
    return defs, surface
