"""Refined Hero section SVG generator (1000 x 450) with 3D Fibonacci sphere-to-portrait morph."""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np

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

SPHERE_RADIUS = 164.0
CAMERA_DIST = 620.0
SPHERE_TILT_RAD = math.radians(13.0)
MORPH_DURATION_S = 4.0


def _morton_codes(px: np.ndarray, py: np.ndarray) -> np.ndarray:
    """Compute 20-bit Morton Z-order codes for 2D coordinates."""
    span_x = max(1e-6, float(px.max() - px.min()))
    span_y = max(1e-6, float(py.max() - py.min()))
    nx = np.clip(((px - px.min()) / span_x * 1023.0).astype(np.uint32), 0, 1023)
    ny = np.clip(((py - py.min()) / span_y * 1023.0).astype(np.uint32), 0, 1023)
    code = np.zeros(len(px), dtype=np.uint32)
    for bit in range(10):
        code |= ((nx >> bit) & 1) << (2 * bit)
        code |= ((ny >> bit) & 1) << (2 * bit + 1)
    return code


def _project_sphere(
    x_s: np.ndarray,
    y_s: np.ndarray,
    z_s: np.ndarray,
    phi_rad: float,
    radius: float,
    z_squash: float = 1.0,
    cx_p: float = 220.0,
    cy_p: float = 220.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rotate Fibonacci sphere points around vertical axis, tilt, and perspective-project."""
    c_p = math.cos(phi_rad)
    s_p = math.sin(phi_rad)
    c_t = math.cos(SPHERE_TILT_RAD)
    s_t = math.sin(SPHERE_TILT_RAD)

    x3 = radius * (x_s * c_p - y_s * s_p)
    z_horiz = radius * (x_s * s_p + y_s * c_p)
    y_vert = -radius * z_s * z_squash

    y_cam = y_vert * c_t - z_horiz * s_t
    z_cam = y_vert * s_t + z_horiz * c_t

    persp = CAMERA_DIST / (CAMERA_DIST - z_cam)
    sx = cx_p + x3 * persp
    sy = cy_p + y_cam * persp
    depth_norm = np.clip((z_cam / max(1.0, radius) + 1.0) * 0.5, 0.0, 1.0)
    return sx, sy, depth_norm


def _match_sphere_to_portrait(
    sx_ref: np.ndarray,
    sy_ref: np.ndarray,
    tx: np.ndarray,
    ty: np.ndarray,
) -> np.ndarray:
    """Deterministic Morton Z-order pairing + vectorized 2-opt swap pass to minimize crossings."""
    n = len(tx)
    s_order = np.argsort(_morton_codes(sx_ref, sy_ref))
    p_order = np.argsort(_morton_codes(tx, ty))

    mapping = np.empty(n, dtype=np.int32)
    mapping[p_order] = s_order

    # Multi-scale Morton-neighborhood swaps
    for stride in (1, 2, 4, 8, 16, 32, 64, 128, 256):
        step = 2 * stride if stride < 64 else stride
        for _ in range(3):
            for offset in (0, 1):
                sel = np.arange(offset, n - stride, step)
                if len(sel) == 0:
                    continue
                a = p_order[sel]
                b = p_order[sel + stride]
                sa = mapping[a]
                sb = mapping[b]
                cur = (sx_ref[sa] - tx[a]) ** 2 + (sy_ref[sa] - ty[a]) ** 2 + (sx_ref[sb] - tx[b]) ** 2 + (sy_ref[sb] - ty[b]) ** 2
                swp = (sx_ref[sb] - tx[a]) ** 2 + (sy_ref[sb] - ty[a]) ** 2 + (sx_ref[sa] - tx[b]) ** 2 + (sy_ref[sa] - ty[b]) ** 2
                imp = swp < cur
                if np.any(imp):
                    ai, bi = a[imp], b[imp]
                    tmp = mapping[ai].copy()
                    mapping[ai] = mapping[bi]
                    mapping[bi] = tmp

    # Deterministic pairwise 2-opt refinement
    rng = np.random.default_rng(42)
    half = n // 2
    for _ in range(60):
        perm = rng.permutation(n)
        a = perm[:half]
        b = perm[half : 2 * half]
        sa = mapping[a]
        sb = mapping[b]
        cur = (sx_ref[sa] - tx[a]) ** 2 + (sy_ref[sa] - ty[a]) ** 2 + (sx_ref[sb] - tx[b]) ** 2 + (sy_ref[sb] - ty[b]) ** 2
        swp = (sx_ref[sb] - tx[a]) ** 2 + (sy_ref[sb] - ty[a]) ** 2 + (sx_ref[sa] - tx[b]) ** 2 + (sy_ref[sa] - ty[b]) ** 2
        imp = swp < cur
        if np.any(imp):
            ai, bi = a[imp], b[imp]
            tmp = mapping[ai].copy()
            mapping[ai] = mapping[bi]
            mapping[bi] = tmp

    return mapping


def _compute_morph_waypoints(dots: list[dict[str, Any]]) -> str:
    """Precompute 5-stage 3D Fibonacci sphere -> silhouette -> portrait morph parameters."""
    n = len(dots)
    tx = np.array([float(d["x"]) for d in dots], dtype=np.float64)
    ty = np.array([float(d["y"]) for d in dots], dtype=np.float64)
    tr = np.array([float(d["r"]) for d in dots], dtype=np.float64)
    tc = [str(d["c"]) for d in dots]

    # Mathematical Fibonacci spherical sampling
    idx = np.arange(n, dtype=np.float64)
    z_s = 1.0 - 2.0 * (idx + 0.5) / n
    theta = idx * math.pi * (3.0 - math.sqrt(5.0))
    r_ring = np.sqrt(np.maximum(0.0, 1.0 - z_s * z_s))
    x_s = r_ring * np.cos(theta)
    y_s = r_ring * np.sin(theta)

    # Keyframe timestamps (seconds, total 4.0s morph):
    # 0.00: tight nascent Fibonacci core
    # 0.50: curved radial bloom (78% radius)
    # 1.00: uniform 3D sphere formed
    # 1.375, 1.75, 2.125, 2.50: smooth vertical-axis rotation (+32 deg/step)
    # 2.90: rapid, coordinated sphere splitting & silhouette deformation
    # 3.45: fast eased mid-morph into portrait features
    # 4.00: final portrait (0,0 offset), followed by 4.0-4.8s overlay blend & 4.8s+ idle drift
    cx_p, cy_p = 220.0, 220.0

    # Project reference sphere at end of rotation (t=2.5s) for crossing-minimized mapping
    sx25_raw, sy25_raw, _ = _project_sphere(x_s, y_s, z_s, math.radians(153.0), SPHERE_RADIUS, 1.0, cx_p, cy_p)
    s_map = _match_sphere_to_portrait(sx25_raw, sy25_raw, tx, ty)

    # Reorder sphere arrays so index i corresponds directly to portrait dot i
    xs = x_s[s_map]
    ys = y_s[s_map]
    zs = z_s[s_map]

    # Stop 0: t=0.00s (compact ordered Fibonacci seed)
    sx0, sy0, _ = _project_sphere(xs, ys, zs, math.radians(0.0), SPHERE_RADIUS * 0.20, 0.35, cx_p, cy_p)
    k0 = np.full(n, 0.45)

    # Stop 1: t=0.50s (78% expansion, gentle spin)
    sx1, sy1, d1 = _project_sphere(xs, ys, zs, math.radians(12.0), SPHERE_RADIUS * 0.78, 0.88, cx_p, cy_p)
    k1 = 0.50 + 0.65 * d1

    # Stops 2..6: t=1.00s, 1.375s, 1.75s, 2.125s, 2.50s (3D sphere rotation)
    rot_angles = (25.0, 57.0, 89.0, 121.0, 153.0)
    rot_frames: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for ang in rot_angles:
        sx_r, sy_r, d_r = _project_sphere(xs, ys, zs, math.radians(ang), SPHERE_RADIUS, 1.0, cx_p, cy_p)
        k_r = 0.54 + 0.72 * d_r
        rot_frames.append((sx_r, sy_r, k_r))

    # Stop 7: t=2.90s (Stage 3: decisive, coordinated splitting & silhouette deformation)
    sx25, sy25, k25 = rot_frames[-1]
    deform_blend = 0.48
    # Coherent radial expansion pulse on outer particles to make the split feel dynamic
    dx_c = tx - cx_p
    dy_c = ty - cy_p
    r_norm = np.sqrt(dx_c * dx_c + dy_c * dy_c) / max(1.0, SPHERE_RADIUS)
    split_push = 14.0 * np.clip(r_norm - 0.35, 0.0, 1.0)
    ang_c = np.arctan2(dy_c, dx_c)
    sx7 = sx25 * (1.0 - deform_blend) + tx * deform_blend + split_push * np.cos(ang_c)
    sy7 = sy25 * (1.0 - deform_blend) + ty * deform_blend + split_push * np.sin(ang_c)
    k7 = k25 * 0.50 + 1.0 * 0.50

    # Stop 8: t=3.45s (Stage 4: fast, smooth convergence onto facial features)
    morph_blend = 0.86
    sx8 = sx25 * (1.0 - morph_blend) + tx * morph_blend
    sy8 = sy25 * (1.0 - morph_blend) + ty * morph_blend
    k8 = k25 * 0.16 + 1.0 * 0.84

    stops = [
        (sx0, sy0, k0),
        (sx1, sy1, k1),
        rot_frames[0],
        rot_frames[1],
        rot_frames[2],
        rot_frames[3],
        rot_frames[4],
        (sx7, sy7, k7),
        (sx8, sy8, k8),
    ]

    # Bucket particles into 4 interleaved idle groups for ultra-subtle Stage 5 breathing
    groups: list[list[str]] = [[], [], [], []]

    for i in range(n):
        vars_parts: list[str] = []
        for s_idx, (sx_arr, sy_arr, k_arr) in enumerate(stops):
            dx = int(round(sx_arr[i] - tx[i]))
            dy = int(round(sy_arr[i] - ty[i]))
            if 2 <= s_idx <= 6:
                kv = f"{k_arr[i]:.1f}".lstrip("0") if 0.0 < k_arr[i] < 1.0 else f"{k_arr[i]:.1f}"
                vars_parts.append(f"--x{s_idx}:{dx};--y{s_idx}:{dy};--k{s_idx}:{kv}")
            else:
                vars_parts.append(f"--x{s_idx}:{dx};--y{s_idx}:{dy}")
        style_str = ";".join(vars_parts)

        groups[i % 4].append(
            f'<circle class="p-dot" cx="{tx[i]:.1f}" cy="{ty[i]:.1f}" r="{tr[i]:.1f}" fill="{tc[i]}" style="{style_str}"/>'
        )

    return "".join(
        f'<g class="idle-g{g_idx}">{"".join(items)}</g>'
        for g_idx, items in enumerate(groups)
    )


def build_hero_svg(config: ProfileConfig) -> str:
    """Build the 1000x450 Hero SVG with 5-stage 3D Fibonacci sphere-to-portrait morph."""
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

    # Subtle cycling technical topics (10.5s cycle)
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

    particles_markup = _compute_morph_waypoints(dots)

    # Exact percentages for 6.5s morph:
    # 0.00s -> 0%, 0.75s -> 11.54%, 1.50s -> 23.08%, 2.00s -> 30.77%, 2.50s -> 38.46%,
    # 3.00s -> 46.15%, 3.50s -> 53.85%, 4.50s -> 69.23%, 5.50s -> 84.62%, 6.50s -> 100%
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
    @keyframes sphereMorph {{
      0%      {{ transform: translate(calc(var(--x0)*1px), calc(var(--y0)*1px)); opacity: 0.42; animation-timing-function: cubic-bezier(0.22, 0.72, 0.32, 1); }}
      12.50%  {{ transform: translate(calc(var(--x1)*1px), calc(var(--y1)*1px)); opacity: 0.76; animation-timing-function: ease-out; }}
      25.00%  {{ transform: translate(calc(var(--x2)*1px), calc(var(--y2)*1px)); opacity: calc(var(--k2) * 1.05 - 0.32); animation-timing-function: linear; }}
      34.38%  {{ transform: translate(calc(var(--x3)*1px), calc(var(--y3)*1px)); opacity: calc(var(--k3) * 1.05 - 0.32); animation-timing-function: linear; }}
      43.75%  {{ transform: translate(calc(var(--x4)*1px), calc(var(--y4)*1px)); opacity: calc(var(--k4) * 1.05 - 0.32); animation-timing-function: linear; }}
      53.13%  {{ transform: translate(calc(var(--x5)*1px), calc(var(--y5)*1px)); opacity: calc(var(--k5) * 1.05 - 0.32); animation-timing-function: linear; }}
      62.50%  {{ transform: translate(calc(var(--x6)*1px), calc(var(--y6)*1px)); opacity: calc(var(--k6) * 1.05 - 0.32); animation-timing-function: cubic-bezier(0.32, 0, 0.18, 1); }}
      72.50%  {{ transform: translate(calc(var(--x7)*1px), calc(var(--y7)*1px)); opacity: calc(var(--k6) * 0.70 + 0.22); animation-timing-function: cubic-bezier(0.22, 0.85, 0.32, 1); }}
      86.25%  {{ transform: translate(calc(var(--x8)*1px), calc(var(--y8)*1px)); opacity: 0.95; animation-timing-function: cubic-bezier(0.16, 1, 0.3, 1); }}
      100%    {{ transform: translate(0px, 0px); opacity: 0.96; }}
    }}

    @keyframes sphereColorTone {{
      0%, 62.50% {{ filter: grayscale(0.58) hue-rotate(-12deg) saturate(1.15) brightness(0.96); }}
      72.50%     {{ filter: grayscale(0.35) hue-rotate(-6deg) saturate(1.08) brightness(0.98); }}
      100%       {{ filter: grayscale(0) hue-rotate(0deg) saturate(1) brightness(1); }}
    }}

    @keyframes idleDriftA {{
      0%, 100% {{ transform: translate(0px, 0px); }}
      50%      {{ transform: translate(0.4px, -0.4px); }}
    }}
    @keyframes idleDriftB {{
      0%, 100% {{ transform: translate(0px, 0px); }}
      50%      {{ transform: translate(-0.4px, 0.4px); }}
    }}
    @keyframes portraitBlend {{
      0%   {{ opacity: 0; }}
      100% {{ opacity: 0.76; }}
    }}
    @keyframes charType {{
      0%   {{ fill-opacity: 0; }}
      100% {{ fill-opacity: 1; }}
    }}
    @keyframes phraseSlotVis {{
      0%, 31.8%  {{ opacity: 1; }}
      33.2%, 100% {{ opacity: 0; }}
    }}
    @keyframes cursorBlink {{
      0%, 49%  {{ opacity: 0.9; }}
      50%, 100% {{ opacity: 0; }}
    }}

    .sphere-tone {{
      animation: sphereColorTone {MORPH_DURATION_S}s ease-in-out forwards;
    }}
    .p-dot {{
      animation: sphereMorph {MORPH_DURATION_S}s linear forwards;
    }}
    .idle-g0 {{ animation: idleDriftA 5.2s ease-in-out 4.8s infinite; }}
    .idle-g1 {{ animation: idleDriftB 5.8s ease-in-out 5.0s infinite; }}
    .idle-g2 {{ animation: idleDriftA 6.4s ease-in-out 5.2s infinite reverse; }}
    .idle-g3 {{ animation: idleDriftB 5.5s ease-in-out 4.9s infinite reverse; }}

    .portrait-detail {{
      opacity: 0;
      animation: portraitBlend 0.8s ease-out 4.0s forwards;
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
  <desc>Developer profile header for {xml_escape(config.name)}, {xml_escape(config.education_line)}, featuring a 3D Fibonacci sphere-to-portrait particle morph animation.</desc>
  <defs>
    {hero_defs}
  </defs>
  <style>
    {hero_css}
  </style>

  {surface_bg}

  <!-- Subtle dark-navy vignette behind portrait -->
  <circle cx="{PORTRAIT_X + PORTRAIT_SIZE // 2}" cy="{PORTRAIT_Y + PORTRAIT_SIZE // 2}" r="220" fill="url(#{uid}-portraitHalo)"/>

  <!-- 7,514-particle 3D Fibonacci sphere-to-portrait morph -->
  <g clip-path="url(#{uid}-cardClip)">
    <g class="sphere-tone" transform="translate({PORTRAIT_X}, {PORTRAIT_Y})">
      {particles_markup}
    </g>
    <g clip-path="url(#{uid}-portraitClip)">
      <image class="portrait-detail" href="{portrait_uri}" x="{PORTRAIT_X}" y="{PORTRAIT_Y}" width="{PORTRAIT_SIZE}" height="{PORTRAIT_SIZE}" preserveAspectRatio="xMidYMid meet"/>
    </g>
  </g>

  <!-- Left column factual developer identity -->
  <g>
    <text x="48" y="{handle_y:.1f}" fill="{theme.soft_blue}" font-family="{xml_escape(FONT_MONO)}" font-size="13" font-weight="500">Hi, I am</text>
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
