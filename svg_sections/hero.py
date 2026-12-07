"""Hero section SVG generator (1000 x 480)."""

from __future__ import annotations

import json
from pathlib import Path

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
    render_backdrop_layers,
    render_char_tspans,
    xml_escape,
)

PORTRAIT_X = 532
PORTRAIT_Y = 20
PORTRAIT_SIZE = 440


def _generate_dot_elements(dots: list[dict], width: int, height: int) -> str:
    """Emit all portrait introductory dots with scattered CSS offsets and staggered delays."""
    parts: list[str] = []
    # Deterministic low-discrepancy scatter across the full 1000x480 card
    golden_x = 0.61803398875
    golden_y = 0.38196601125
    for idx, d in enumerate(dots):
        tx = float(d["x"])
        ty = float(d["y"])
        r = float(d["r"])
        col = d["c"]

        # Scattered initial coordinates across the card
        u = ((idx * golden_x + 0.13) % 1.0)
        v = ((idx * golden_y + 0.29) % 1.0)
        sx = 32.0 + u * (width - 64.0)
        sy = 24.0 + v * (height - 48.0)

        dx = sx - (PORTRAIT_X + tx)
        dy = sy - (PORTRAIT_Y + ty)
        delay = (idx % 67) * 0.01  # 0.00s .. 0.66s
        parts.append(
            f'<circle class="p-dot" cx="{tx:.1f}" cy="{ty:.1f}" r="{r:.2f}" '
            f'fill="{col}" style="--dx:{dx:.1f}px;--dy:{dy:.1f}px;--d:{delay:.2f}s"/>'
        )
    return "".join(parts)


def build_hero_svg(config: ProfileConfig) -> str:
    """Build the 1000x480 animated Hero SVG."""
    theme = config.theme
    uid = "hero"
    defs_base, css_base, body_bg = render_backdrop_layers(
        SECTION_WIDTH, HERO_HEIGHT, uid, theme, seed=11, star_count=28, bokeh_count=8
    )

    with INTRO_DOTS_PATH.open("r", encoding="utf-8") as fh:
        dots_payload = json.load(fh)
    dots = dots_payload["dots"]
    portrait_uri = encode_webp_data_uri(PORTRAIT_WEBP_PATH)

    # Fit left-column text safely inside x=48..516 (max_width=468)
    max_text_w = 468.0
    name_lines, name_size = fit_text_lines(
        config.name, max_text_w, start_size=42.0, min_size=22.0, max_lines=2
    )
    role_lines, role_size = fit_text_lines(
        config.role_line, max_text_w, start_size=18.5, min_size=12.0, max_lines=2
    )
    extra_lines, extra_size = fit_text_lines(
        config.extra_line, max_text_w, start_size=15.0, min_size=11.5, max_lines=1
    )
    tagline_lines, tagline_size = fit_text_lines(
        config.tagline, max_text_w, start_size=15.5, min_size=12.0, max_lines=2
    )

    # Compute vertical positions dynamically so wrapped lines never collide or hit terminal box
    y_cursor = 64.0
    hi_y = y_cursor
    y_cursor += 42.0

    name_ys: list[float] = []
    name_line_h = name_size * 1.16
    for i in range(len(name_lines)):
        name_ys.append(y_cursor + i * name_line_h)
    y_cursor += len(name_lines) * name_line_h + 10.0

    role_ys: list[float] = []
    role_line_h = role_size * 1.32
    for i in range(len(role_lines)):
        role_ys.append(y_cursor + i * role_line_h)
    y_cursor += len(role_lines) * role_line_h + 10.0

    extra_y = y_cursor + 4.0
    y_cursor = extra_y + 30.0

    tagline_ys: list[float] = []
    tagline_line_h = tagline_size * 1.32
    for i in range(len(tagline_lines)):
        tagline_ys.append(y_cursor + i * tagline_line_h)

    # Terminal rotating phrases pill anchored near bottom-left
    term_x, term_y, term_w, term_h = 48, 382, 468, 52

    # Build character-by-character <tspan> elements
    t_delay = 0.20
    hi_tspans = render_char_tspans("HI, I'M", start_delay=t_delay, step_delay=0.05)
    t_delay += 7 * 0.05 + 0.12

    name_svg_lines: list[str] = []
    for idx, line in enumerate(name_lines):
        tspans = render_char_tspans(line, start_delay=t_delay, step_delay=0.055)
        t_delay += len(line) * 0.055 + 0.05
        name_svg_lines.append(
            f'<text x="48" y="{name_ys[idx]:.1f}" fill="{theme.text_primary}" '
            f'font-family="{xml_escape(FONT_SANS)}" font-size="{name_size:.1f}" '
            f'font-weight="700" letter-spacing="-0.4" filter="url(#{uid}-textGlow)" '
            f'xml:space="preserve">{tspans}</text>'
        )

    role_svg_lines: list[str] = []
    t_delay += 0.08
    for idx, line in enumerate(role_lines):
        tspans = render_char_tspans(line, start_delay=t_delay, step_delay=0.025)
        t_delay += len(line) * 0.025 + 0.04
        role_svg_lines.append(
            f'<text x="48" y="{role_ys[idx]:.1f}" fill="{theme.lavender}" '
            f'font-family="{xml_escape(FONT_SANS)}" font-size="{role_size:.1f}" '
            f'font-weight="600" xml:space="preserve">{tspans}</text>'
        )

    t_delay += 0.08
    extra_tspans = render_char_tspans(extra_lines[0], start_delay=t_delay, step_delay=0.022)
    t_delay += len(extra_lines[0]) * 0.022 + 0.10

    tagline_svg_lines: list[str] = []
    for idx, line in enumerate(tagline_lines):
        tspans = render_char_tspans(line, start_delay=t_delay, step_delay=0.022)
        t_delay += len(line) * 0.022 + 0.04
        tagline_svg_lines.append(
            f'<text x="48" y="{tagline_ys[idx]:.1f}" fill="{theme.text_secondary}" '
            f'font-family="{xml_escape(FONT_SANS)}" font-size="{tagline_size:.1f}" '
            f'font-weight="400" xml:space="preserve">{tspans}</text>'
        )

    # Cycling phrases: 3 non-overlapping 4s windows over a 12s infinite cycle
    # Use monospace font inside terminal pill so cursor steps align crisply
    phrases = list(config.phrases)
    max_phrase_len = max(len(p) for p in phrases)
    phrase_font_size = 13.8
    if max_phrase_len * phrase_font_size * 0.605 > (term_w - 58):
        phrase_font_size = round((term_w - 58) / (max_phrase_len * 0.605), 1)
    char_advance = phrase_font_size * 0.602

    # Keyframes for cycling characters across 12s cycle (active slot = 0%..32.5%)
    phrase_char_kfs: list[str] = []
    for j in range(max_phrase_len):
        # Reveal across 1.5% .. 18.0% of the 12s cycle (~0.18s .. 2.16s inside its 4s window)
        appear_pct = 1.5 + (j / max(1, max_phrase_len)) * 16.5
        pre_pct = max(0.1, appear_pct - 0.15)
        phrase_char_kfs.append(
            f"@keyframes pChar{j} {{ "
            f"0%, {pre_pct:.2f}% {{ fill-opacity: 0; }} "
            f"{appear_pct:.2f}%, 31.2% {{ fill-opacity: 1; }} "
            f"32.6%, 100% {{ fill-opacity: 0; }} }}"
        )

    phrase_groups: list[str] = []
    cursor_kfs: list[str] = []
    phrase_text_x = term_x + 36
    phrase_text_y = term_y + 31

    for idx, phrase in enumerate(phrases):
        delay_s = idx * 4.0
        n_chars = len(phrase)
        end_dx = round(n_chars * char_advance + 3.0, 1)
        end_pct = 1.5 + (n_chars / max(1, max_phrase_len)) * 16.5

        cursor_kfs.append(
            f"@keyframes curMove{idx} {{ "
            f"0%, 1.4% {{ transform: translateX(0px); }} "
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
            f'  <g style="animation: curMove{idx} 12s steps({n_chars}, end) {delay_s:.1f}s infinite">'
            f'    <rect class="term-cursor" x="{phrase_text_x}" y="{term_y + 17}" width="2.5" height="19" rx="1" fill="{theme.soft_blue}"/>'
            f'  </g>'
            f'</g>'
        )

    dots_markup = _generate_dot_elements(dots, SECTION_WIDTH, HERO_HEIGHT)

    hero_defs = f"""
    {defs_base}
    <radialGradient id="{uid}-portraitHalo" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{theme.soft_blue}" stop-opacity="0.34"/>
      <stop offset="55%" stop-color="{theme.lavender}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{theme.bg_primary}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="{uid}-sweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme.text_primary}" stop-opacity="0"/>
      <stop offset="45%" stop-color="{theme.lavender}" stop-opacity="0.22"/>
      <stop offset="55%" stop-color="{theme.text_primary}" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="{theme.soft_blue}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="{uid}-portraitClip">
      <rect x="{PORTRAIT_X}" y="{PORTRAIT_Y}" width="{PORTRAIT_SIZE}" height="{PORTRAIT_SIZE}" rx="20"/>
    </clipPath>
    """

    hero_css = f"""
    {css_base}
    @keyframes dotFly {{
      0% {{
        transform: translate(var(--dx), var(--dy)) scale(0.55);
        opacity: 0.80;
      }}
      82% {{
        transform: translate(0px, 0px) scale(1);
        opacity: 0.98;
      }}
      100% {{
        transform: translate(0px, 0px) scale(1);
        opacity: 0.96;
      }}
    }}
    @keyframes portraitReveal {{
      0% {{ opacity: 0; }}
      100% {{ opacity: 1; }}
    }}
    @keyframes lightSweep {{
      0% {{ transform: translateX(-320px) rotate(18deg); opacity: 0; }}
      20% {{ opacity: 0.95; }}
      80% {{ opacity: 0.95; }}
      100% {{ transform: translateX(520px) rotate(18deg); opacity: 0; }}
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
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0; }}
    }}
    .p-dot {{
      animation: dotFly 2.75s cubic-bezier(0.16, 1, 0.3, 1) var(--d) both;
    }}
    .portrait-detail {{
      opacity: 0;
      animation: portraitReveal 1.15s ease-out 2.85s forwards;
    }}
    .light-sweep {{
      opacity: 0;
      animation: lightSweep 1.7s ease-in-out 3.35s both;
    }}
    .type-char {{
      fill-opacity: 0;
      animation: charType 0.08s ease-out forwards;
    }}
    .phrase-slot {{
      opacity: 0;
      animation: phraseSlotVis 12s linear infinite;
    }}
    .p-char {{
      fill-opacity: 0;
      animation-duration: 12s;
      animation-timing-function: linear;
      animation-iteration-count: infinite;
    }}
    .term-cursor {{
      animation: cursorBlink 0.9s steps(2, start) infinite;
    }}
    {"".join(phrase_char_kfs)}
    {"".join(cursor_kfs)}
    """

    title_text = xml_escape(f"{config.name} — {config.role_line}")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SECTION_WIDTH}" height="{HERO_HEIGHT}" viewBox="0 0 {SECTION_WIDTH} {HERO_HEIGHT}" role="img" aria-labelledby="{uid}-title">
  <title id="{uid}-title">{title_text}</title>
  <desc>Animated hero card introducing {xml_escape(config.name)}, {xml_escape(config.extra_line)}, featuring a hexagonal-dot portrait assembly animation and typewriter text.</desc>
  <defs>
    {hero_defs}
  </defs>
  <style>
    {hero_css}
  </style>

  {body_bg}

  <!-- Subtle right-side portrait atmospheric halo -->
  <circle cx="{PORTRAIT_X + PORTRAIT_SIZE // 2}" cy="{PORTRAIT_Y + PORTRAIT_SIZE // 2}" r="228" fill="url(#{uid}-portraitHalo)"/>

  <!-- Portrait introductory dots (assembled from scattered card offsets in ~3s) -->
  <g transform="translate({PORTRAIT_X}, {PORTRAIT_Y})">
    {dots_markup}
  </g>

  <!-- Detailed hex-dot portrait fading in once dots assemble, followed by light sweep -->
  <g clip-path="url(#{uid}-portraitClip)">
    <image class="portrait-detail" href="{portrait_uri}" x="{PORTRAIT_X}" y="{PORTRAIT_Y}" width="{PORTRAIT_SIZE}" height="{PORTRAIT_SIZE}" preserveAspectRatio="xMidYMid meet"/>
    <rect class="light-sweep" x="{PORTRAIT_X}" y="{PORTRAIT_Y - 60}" width="130" height="{PORTRAIT_SIZE + 120}" fill="url(#{uid}-sweepGrad)"/>
  </g>

  <!-- Left column typography (one tspan per character) -->
  <g>
    <text x="48" y="{hi_y:.1f}" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_SANS)}" font-size="13.5" font-weight="700" letter-spacing="3.2" xml:space="preserve">{hi_tspans}</text>
    {"".join(name_svg_lines)}
    {"".join(role_svg_lines)}
    <g>
      <circle cx="53" cy="{extra_y - 4.5:.1f}" r="3.2" fill="{theme.soft_blue}" opacity="0.9"/>
      <text x="65" y="{extra_y:.1f}" fill="{theme.text_secondary}" font-family="{xml_escape(FONT_SANS)}" font-size="{extra_size:.1f}" font-weight="500" xml:space="preserve">{extra_tspans}</text>
    </g>
    <line x1="48" y1="{extra_y + 15:.1f}" x2="210" y2="{extra_y + 15:.1f}" stroke="{theme.lavender}" stroke-opacity="0.35" stroke-width="1"/>
    {"".join(tagline_svg_lines)}
  </g>

  <!-- Rotating typed phrases pill -->
  <g>
    <rect x="{term_x}" y="{term_y}" width="{term_w}" height="{term_h}" rx="12" fill="#0B1330" fill-opacity="0.82" stroke="{theme.deep_blue}" stroke-opacity="0.7" stroke-width="1.1"/>
    <text x="{term_x + 17}" y="{phrase_text_y}" fill="{theme.lavender}" font-family="{xml_escape(FONT_MONO)}" font-size="{phrase_font_size:.1f}" font-weight="700">&gt;</text>
    {"".join(phrase_groups)}
  </g>
</svg>
"""
