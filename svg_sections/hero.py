"""Refined minimal Hero section SVG generator (1000 x 450)."""

from __future__ import annotations

import json

from config import (
    HERO_HEIGHT,
    INTRO_DOTS_PATH,
    PORTRAIT_WEBP_PATH,
    SECTION_WIDTH,
    ProfileConfig,
)
from svg_sections.common import (
    FONT_MONO,
    FONT_SANS,
    encode_webp_data_uri,
    fit_text_lines,
    render_char_tspans,
    render_minimal_surface,
    xml_escape,
)

PORTRAIT_X = 538
PORTRAIT_Y = 5
PORTRAIT_SIZE = 440


def _generate_dot_elements(dots: list[dict], width: int, height: int) -> str:
    """Emit all 7,514 portrait dots with scattered CSS offsets and staggered delays."""
    parts: list[str] = []
    golden_x = 0.61803398875
    golden_y = 0.38196601125
    for idx, d in enumerate(dots):
        tx = float(d["x"])
        ty = float(d["y"])
        r = float(d["r"])
        col = d["c"]

        u = (idx * golden_x + 0.13) % 1.0
        v = (idx * golden_y + 0.29) % 1.0
        sx = 28.0 + u * (width - 56.0)
        sy = 20.0 + v * (height - 40.0)

        dx = sx - (PORTRAIT_X + tx)
        dy = sy - (PORTRAIT_Y + ty)
        delay = (idx % 67) * 0.01  # 0.00s .. 0.66s
        parts.append(
            f'<circle class="p-dot" cx="{tx:.1f}" cy="{ty:.1f}" r="{r:.2f}" '
            f'fill="{col}" style="--dx:{dx:.1f}px;--dy:{dy:.1f}px;--d:{delay:.2f}s"/>'
        )
    return "".join(parts)


def build_hero_svg(config: ProfileConfig) -> str:
    """Build the 1000x450 minimal animated Hero SVG."""
    theme = config.theme
    uid = "hero"
    defs_base, surface_bg = render_minimal_surface(SECTION_WIDTH, HERO_HEIGHT, uid, theme)

    with INTRO_DOTS_PATH.open("r", encoding="utf-8") as fh:
        dots_payload = json.load(fh)
    dots = dots_payload["dots"]
    portrait_uri = encode_webp_data_uri(PORTRAIT_WEBP_PATH)

    # Fit left-column text safely inside x=48..518 (max_width=470)
    max_text_w = 470.0
    name_lines, name_size = fit_text_lines(
        config.name, max_text_w, start_size=38.0, min_size=22.0, max_lines=2
    )
    edu_lines, edu_size = fit_text_lines(
        config.education_line, max_text_w, start_size=15.5, min_size=11.5, max_lines=2
    )
    interest_lines, interest_size = fit_text_lines(
        config.interests_line, max_text_w, start_size=14.0, min_size=11.5, max_lines=2
    )

    y_cursor = 72.0
    handle_y = y_cursor
    y_cursor += 46.0

    name_ys: list[float] = []
    name_line_h = name_size * 1.18
    for i in range(len(name_lines)):
        name_ys.append(y_cursor + i * name_line_h)
    y_cursor += len(name_lines) * name_line_h + 10.0

    edu_ys: list[float] = []
    edu_line_h = edu_size * 1.35
    for i in range(len(edu_lines)):
        edu_ys.append(y_cursor + i * edu_line_h)
    y_cursor += len(edu_lines) * edu_line_h + 14.0

    sep_y = y_cursor
    y_cursor += 24.0

    interest_lbl_y = y_cursor
    y_cursor += 22.0
    interest_ys: list[float] = []
    interest_line_h = interest_size * 1.35
    for i in range(len(interest_lines)):
        interest_ys.append(y_cursor + i * interest_line_h)

    # Concise rotating technical topics bar anchored cleanly near bottom-left
    topic_x, topic_y, topic_w, topic_h = 48, 358, 320, 40

    # Name typing animation (one <tspan> per character, animated fill-opacity)
    t_delay = 0.20
    name_svg_lines: list[str] = []
    for idx, line in enumerate(name_lines):
        tspans = render_char_tspans(line, start_delay=t_delay, step_delay=0.05)
        t_delay += len(line) * 0.05 + 0.04
        name_svg_lines.append(
            f'<text x="48" y="{name_ys[idx]:.1f}" fill="{theme.text_primary}" '
            f'font-family="{xml_escape(FONT_SANS)}" font-size="{name_size:.1f}" '
            f'font-weight="700" letter-spacing="-0.4" xml:space="preserve">{tspans}</text>'
        )

    # Static educational & technical interest lines (always visible from t=0)
    edu_svg_lines = [
        f'<text x="48" y="{edu_ys[i]:.1f}" fill="{theme.lavender}" '
        f'font-family="{xml_escape(FONT_SANS)}" font-size="{edu_size:.1f}" '
        f'font-weight="500">{xml_escape(ln)}</text>'
        for i, ln in enumerate(edu_lines)
    ]
    interest_svg_lines = [
        f'<text x="48" y="{interest_ys[i]:.1f}" fill="{theme.text_primary}" '
        f'font-family="{xml_escape(FONT_SANS)}" font-size="{interest_size:.1f}" '
        f'font-weight="400" opacity="0.92">{xml_escape(ln)}</text>'
        for i, ln in enumerate(interest_lines)
    ]

    # Subtle cycling technical topics: 3 non-overlapping 3.5s slots over a 10.5s infinite cycle
    phrases = list(config.phrases)
    max_phrase_len = max(len(p) for p in phrases)
    phrase_font_size = 13.0
    char_advance = phrase_font_size * 0.602

    phrase_char_kfs: list[str] = []
    for j in range(max_phrase_len):
        appear_pct = 0.8 + (j / max(1, max_phrase_len)) * 13.0
        pre_pct = max(0.05, appear_pct - 0.12)
        phrase_char_kfs.append(
            f"@keyframes pChar{j} {{ "
            f"0%, {pre_pct:.2f}% {{ fill-opacity: 0; }} "
            f"{appear_pct:.2f}%, 31.2% {{ fill-opacity: 1; }} "
            f"32.6%, 100% {{ fill-opacity: 0; }} }}"
        )

    phrase_groups: list[str] = []
    cursor_kfs: list[str] = []
    phrase_text_x = topic_x + 30
    phrase_text_y = topic_y + 24.5

    for idx, phrase in enumerate(phrases):
        delay_s = idx * 3.5
        n_chars = len(phrase)
        end_dx = round(n_chars * char_advance + 3.0, 1)
        end_pct = 0.8 + (n_chars / max(1, max_phrase_len)) * 13.0

        cursor_kfs.append(
            f"@keyframes curMove{idx} {{ "
            f"0%, 0.7% {{ transform: translateX(0px); }} "
            f"{end_pct:.2f}%, 32.5% {{ transform: translateX({end_dx}px); }} "
            f"32.6%, 100% {{ transform: translateX(0px); }} }}"
        )

        p_tspans: list[str] = []
        for j, ch in enumerate(phrase):
            p_tspans.append(
                f'<tspan class="p-char" style="animation-name:pChar{j};'
                f'animation-delay:{delay_s:.1f}s">{xml_escape(ch)}</tspan>'
            )

        phrase_groups.append(
            f'<g class="phrase-slot" style="animation-delay:{delay_s:.1f}s">'
            f'  <text x="{phrase_text_x}" y="{phrase_text_y}" fill="{theme.text_primary}" '
            f'font-family="{xml_escape(FONT_MONO)}" font-size="{phrase_font_size:.1f}" '
            f'font-weight="500" xml:space="preserve">{"".join(p_tspans)}</text>'
            f'  <g style="animation: curMove{idx} 10.5s steps({n_chars}, end) {delay_s:.1f}s infinite">'
            f'    <rect class="term-cursor" x="{phrase_text_x}" y="{topic_y + 12}" width="2" height="16" rx="0.5" fill="{theme.soft_blue}"/>'
            f'  </g>'
            f'</g>'
        )

    dots_markup = _generate_dot_elements(dots, SECTION_WIDTH, HERO_HEIGHT)

    hero_defs = f"""
    {defs_base}
    <radialGradient id="{uid}-portraitHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#172448" stop-opacity="0.55"/>
      <stop offset="70%" stop-color="{theme.bg_secondary}" stop-opacity="0.15"/>
      <stop offset="100%" stop-color="{theme.bg_primary}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="{uid}-portraitClip">
      <rect x="{PORTRAIT_X}" y="{PORTRAIT_Y}" width="{PORTRAIT_SIZE}" height="{PORTRAIT_SIZE}" rx="8"/>
    </clipPath>
    """

    hero_css = f"""
    @keyframes dotFly {{
      0% {{
        transform: translate(var(--dx), var(--dy)) scale(0.55);
        opacity: 0.78;
      }}
      82% {{
        transform: translate(0px, 0px) scale(1);
        opacity: 0.96;
      }}
      100% {{
        transform: translate(0px, 0px) scale(1);
        opacity: 0.95;
      }}
    }}
    @keyframes portraitReveal {{
      0% {{ opacity: 0; }}
      100% {{ opacity: 1; }}
    }}
    @keyframes charType {{
      0% {{ fill-opacity: 0; }}
      100% {{ fill-opacity: 1; }}
    }}
    @keyframes phraseSlotVis {{
      0%, 31.8% {{ opacity: 1; }}
      33.2%, 100% {{ opacity: 0; }}
    }}
    @keyframes cursorBlink {{
      0%, 49% {{ opacity: 0.9; }}
      50%, 100% {{ opacity: 0; }}
    }}
    .p-dot {{
      animation: dotFly 2.75s cubic-bezier(0.16, 1, 0.3, 1) var(--d) both;
    }}
    .portrait-detail {{
      opacity: 0;
      animation: portraitReveal 1.0s ease-out 2.85s forwards;
    }}
    .type-char {{
      fill-opacity: 0;
      animation: charType 0.08s ease-out forwards;
    }}
    .phrase-slot {{
      opacity: 0;
      animation: phraseSlotVis 10.5s linear infinite;
    }}
    .p-char {{
      fill-opacity: 0;
      animation-duration: 10.5s;
      animation-timing-function: linear;
      animation-iteration-count: infinite;
    }}
    .term-cursor {{
      animation: cursorBlink 0.95s steps(2, start) infinite;
    }}
    {"".join(phrase_char_kfs)}
    {"".join(cursor_kfs)}
    """

    title_text = xml_escape(f"{config.name} — {config.education_line}")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{HERO_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {HERO_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">{title_text}</title>
  <desc>Developer profile header for {xml_escape(config.name)}, {xml_escape(config.education_line)}, with hexagonal-dot portrait assembly animation.</desc>
  <defs>
    {hero_defs}
  </defs>
  <style>
    {hero_css}
  </style>

  {surface_bg}

  <!-- Subtle dark-navy vignette behind portrait -->
  <circle cx="{PORTRAIT_X + PORTRAIT_SIZE // 2}" cy="{PORTRAIT_Y + PORTRAIT_SIZE // 2}" r="220" fill="url(#{uid}-portraitHalo)"/>

  <!-- 7,514-particle portrait assembly animation -->
  <g clip-path="url(#{uid}-cardClip)">
    <g transform="translate({PORTRAIT_X}, {PORTRAIT_Y})">
      {dots_markup}
    </g>
    <g clip-path="url(#{uid}-portraitClip)">
      <image class="portrait-detail" href="{portrait_uri}" x="{PORTRAIT_X}" y="{PORTRAIT_Y}" width="{PORTRAIT_SIZE}" height="{PORTRAIT_SIZE}" preserveAspectRatio="xMidYMid meet"/>
    </g>
  </g>

  <!-- Left column factual developer identity -->
  <g>
    <text x="48" y="{handle_y:.1f}" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_MONO)}" font-size="13" font-weight="500">@{xml_escape(config.username)}</text>
    {"".join(name_svg_lines)}
    {"".join(edu_svg_lines)}
    <line x1="48" y1="{sep_y:.1f}" x2="176" y2="{sep_y:.1f}" stroke="{theme.border_subtle}" stroke-width="1"/>
    <text x="48" y="{interest_lbl_y:.1f}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_MONO)}" font-size="11" letter-spacing="0.8">TECHNICAL INTERESTS</text>
    {"".join(interest_svg_lines)}
  </g>

  <!-- Subtle rotating technical focus -->
  <g>
    <rect x="{topic_x}" y="{topic_y}" width="{topic_w}" height="{topic_h}" rx="8" fill="#0B101B" stroke="{theme.border_subtle}" stroke-width="1"/>
    <text x="{topic_x + 14}" y="{phrase_text_y}" fill="{theme.lavender}" font-family="{xml_escape(FONT_MONO)}" font-size="{phrase_font_size:.1f}" font-weight="600">&gt;</text>
    {"".join(phrase_groups)}
  </g>
</svg>
"""
