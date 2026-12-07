"""Portrait segmentation, hexagonal-dot rendering, bloom/rim glow, and dot extraction.

Separated from GitHub statistics generation so CI workflows can rebuild SVG assets
from the derived files in assets/derived/ without accessing the original photograph.
"""

from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from config import (
    BASE_DIR,
    DERIVED_DIR,
    HEADSHOT_WEBP_PATH,
    INTRO_DOTS_PATH,
    PORTRAIT_WEBP_PATH,
    SOURCE_PHOTO_CANDIDATES,
    ThemePalette,
)

# Output dimensions for the derived portrait embedded on the Hero right side
PORTRAIT_WIDTH = 440
PORTRAIT_HEIGHT = 440
HEADSHOT_SIZE = 240


def find_source_photo(base_dir: Path = BASE_DIR) -> Path | None:
    """Return the first matching source photograph path if present."""
    for name in SOURCE_PHOTO_CANDIDATES:
        candidate = base_dir / name
        if candidate.is_file():
            return candidate
    return None


def _fit_background_plane(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fit a linear 2D RGB plane to outer wall regions and return (pred_rgb, sample_mask)."""
    h, w, _ = rgb.shape
    sample_mask = np.zeros((h, w), dtype=bool)
    # Top strip excluding central cap area
    sample_mask[: max(8, int(0.05 * h)), : int(0.28 * w)] = True
    sample_mask[: max(8, int(0.05 * h)), int(0.72 * w) : int(0.97 * w)] = True
    # Upper-left and upper-right wall margins (above shoulders)
    sample_mask[int(0.05 * h) : int(0.42 * h), int(0.02 * w) : int(0.16 * w)] = True
    sample_mask[int(0.05 * h) : int(0.42 * h), int(0.84 * w) : int(0.97 * w)] = True

    ys, xs = np.where(sample_mask)
    # Normalize coordinates for numerical stability
    xn = xs.astype(np.float64) / w
    yn = ys.astype(np.float64) / h
    design = np.column_stack([xn, yn, np.ones_like(xn)])

    # Robust two-pass fit (reject outliers far from initial plane)
    vals = rgb[ys, xs].astype(np.float64)
    coeffs, _, _, _ = np.linalg.lstsq(design, vals, rcond=None)
    pred_sample = design @ coeffs
    err = np.linalg.norm(vals - pred_sample, axis=1)
    med_err = np.median(err)
    inliers = err <= max(18.0, med_err * 2.5)
    if np.sum(inliers) > 50:
        coeffs, _, _, _ = np.linalg.lstsq(design[inliers], vals[inliers], rcond=None)

    gy, gx = np.mgrid[0:h, 0:w]
    gxn = gx.astype(np.float64) / w
    gyn = gy.astype(np.float64) / h
    pred_rgb = (
        gxn[..., None] * coeffs[0]
        + gyn[..., None] * coeffs[1]
        + coeffs[2]
    )
    return pred_rgb, sample_mask


def _connected_background_flood(bg_candidate: np.ndarray) -> np.ndarray:
    """Flood-fill 4-connected background starting from top and upper side edges."""
    h, w = bg_candidate.shape
    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()

    def seed(y: int, x: int) -> None:
        if 0 <= y < h and 0 <= x < w and bg_candidate[y, x] and not visited[y, x]:
            visited[y, x] = True
            q.append((y, x))

    for x in range(w):
        seed(0, x)
        seed(1, x)
    for y in range(int(0.75 * h)):
        seed(y, 0)
        seed(y, 1)
        seed(y, w - 1)
        seed(y, w - 2)

    while q:
        cy, cx = q.popleft()
        if cy > 0 and bg_candidate[cy - 1, cx] and not visited[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and bg_candidate[cy + 1, cx] and not visited[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and bg_candidate[cy, cx - 1] and not visited[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and bg_candidate[cy, cx + 1] and not visited[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))

    return visited


def _keep_major_foreground_components(fg_mask: np.ndarray, min_frac: float = 0.015) -> np.ndarray:
    """Remove small specks by keeping connected foreground regions above min_frac of image area."""
    h, w = fg_mask.shape
    min_pixels = int(h * w * min_frac)
    visited = np.zeros((h, w), dtype=bool)
    cleaned = np.zeros((h, w), dtype=bool)

    for sy in range(h):
        for sx in range(w):
            if not fg_mask[sy, sx] or visited[sy, sx]:
                continue
            comp: list[tuple[int, int]] = []
            q: deque[tuple[int, int]] = deque([(sy, sx)])
            visited[sy, sx] = True
            while q:
                cy, cx = q.popleft()
                comp.append((cy, cx))
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and fg_mask[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        q.append((ny, nx))
            if len(comp) >= min_pixels:
                for py, px in comp:
                    cleaned[py, px] = True
    return cleaned


def segment_foreground(img: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Segment subject from plain background using thresholding, connectivity, speck removal, hole filling & smoothing.

    Returns (rgba_uint8_array, wall_rgb_float_array).
    """
    # Work at a manageable resolution for fast exact flood-fill, then scale mask smoothly
    orig_w, orig_h = img.size
    rgb_full = np.asarray(img.convert("RGB"), dtype=np.float64)

    work_w = 480
    work_h = max(1, round(orig_h * work_w / orig_w))
    img_work = img.convert("RGB").resize((work_w, work_h), Image.Resampling.BILINEAR)
    rgb = np.asarray(img_work, dtype=np.float64)

    pred_wall, _ = _fit_background_plane(rgb)
    diff = np.linalg.norm(rgb - pred_wall, axis=2)

    # Also measure chroma/luma similarity so low-contrast wall shadows still classify cleanly
    luma_rgb = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    luma_wall = 0.299 * pred_wall[..., 0] + 0.587 * pred_wall[..., 1] + 0.114 * pred_wall[..., 2]
    luma_diff = np.abs(luma_rgb - luma_wall)

    # Thresholding
    bg_candidate = (diff < 30.0) & (luma_diff < 28.0)

    # Force outermost right thin strip (possible mirror/door edge) to candidate if bright enough
    bg_candidate[:, -4:] = bg_candidate[:, -4:] | (luma_rgb[:, -4:] > 130.0)

    # Background connectivity flood fill (automatically fills enclosed foreground holes like cap logo!)
    bg_connected = _connected_background_flood(bg_candidate)
    fg_raw = ~bg_connected

    # Speck removal
    fg_clean = _keep_major_foreground_components(fg_raw, min_frac=0.015)

    # Hole filling again via connected complement from border on fg_clean
    bg_after = _connected_background_flood(~fg_clean)
    fg_filled = ~bg_after

    # Edge smoothing via morphological close + open + Gaussian feathering
    mask_pil = Image.fromarray((fg_filled.astype(np.uint8) * 255), mode="L")
    mask_pil = mask_pil.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    mask_pil = mask_pil.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    mask_full = mask_pil.resize((orig_w, orig_h), Image.Resampling.BICUBIC)
    mask_full = mask_full.filter(ImageFilter.GaussianBlur(radius=2.6))

    alpha = np.asarray(mask_full, dtype=np.float64) / 255.0
    # Crisp ramp to tighten boundary while keeping smooth anti-aliased edge
    alpha = np.clip((alpha - 0.18) / 0.68, 0.0, 1.0)

    # Background color decontamination on semi-transparent boundary pixels
    pred_full, _ = _fit_background_plane(rgb_full)
    decontam = rgb_full.copy()
    edge = (alpha > 0.02) & (alpha < 0.92)
    a_safe = np.maximum(alpha[edge, None], 0.35)
    decontam[edge] = np.clip(
        (rgb_full[edge] - (1.0 - a_safe) * pred_full[edge]) / a_safe,
        0.0,
        255.0,
    )

    rgba = np.zeros((orig_h, orig_w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(decontam, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba, pred_full


def _hex_to_rgb(hex_color: str) -> np.ndarray:
    h = hex_color.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float64)


def _theme_tint_color(
    src_rgb: np.ndarray,
    theme: ThemePalette,
    face_weight: np.ndarray,
) -> np.ndarray:
    """Blend source photo colours with Deep Blue & Lavender theme while preserving facial likeness."""
    deep_blue = _hex_to_rgb(theme.deep_blue)       # #2448A8
    bg_sec = _hex_to_rgb(theme.bg_secondary)       # #101B3D
    soft_blue = _hex_to_rgb(theme.soft_blue)       # #82B1FF
    lavender = _hex_to_rgb(theme.lavender)         # #B8A5F5
    highlight = _hex_to_rgb("#DCD6FA")             # Controlled soft lavender highlight (avoids washout)

    # Very mild exposure lift to preserve midtone shading and facial contours
    lifted = 255.0 * np.power(np.clip(src_rgb / 255.0, 0.0, 1.0), 0.90)

    # Normalized luminance [0, 1]
    luma = (0.299 * lifted[..., 0] + 0.587 * lifted[..., 1] + 0.114 * lifted[..., 2]) / 255.0
    luma_c = np.clip((luma - 0.05) / 0.88, 0.0, 1.0)

    # Theme gradient ramp from Deep Blue shadows -> Soft Blue/Lavender mids -> Soft Lavender highlights
    palette_rgb = np.zeros_like(lifted)
    stops = [0.0, 0.28, 0.55, 0.80, 1.0]
    cols = [bg_sec, deep_blue, soft_blue, lavender, highlight]
    for i in range(len(stops) - 1):
        s0, s1 = stops[i], stops[i + 1]
        c0, c1 = cols[i], cols[i + 1]
        m = (luma_c >= s0) & (luma_c <= s1 if i == len(stops) - 2 else luma_c < s1)
        t = ((luma_c[m] - s0) / max(1e-6, s1 - s0))[..., None]
        palette_rgb[m] = c0 * (1.0 - t) + c1 * t

    # Preserve strong natural tones and shading in the face/eyes region
    src_weight = 0.48 + 0.28 * face_weight[..., None]
    blended = lifted * src_weight + palette_rgb * (1.0 - src_weight)
    blended = np.clip(blended + np.array([4.0, 6.0, 18.0]), 0.0, 255.0)
    return blended


def _crop_portrait_and_headshot(
    rgba: np.ndarray,
) -> tuple[Image.Image, Image.Image]:
    """Produce tightly framed square portrait (with soft lower torso fade) and face headshot crop."""
    h, w, _ = rgba.shape
    alpha = rgba[..., 3]
    ys, xs = np.where(alpha > 32)
    top_y = int(ys.min())
    min_x = int(xs.min())
    max_x = int(xs.max())

    # Estimate head center X from upper 42% of foreground silhouette (cap + head)
    upper_ys, upper_xs = np.where(alpha[: int(0.45 * h), :] > 64)
    head_cx = int(np.median(upper_xs)) if len(upper_xs) > 0 else (min_x + max_x) // 2
    head_top = int(upper_ys.min()) if len(upper_ys) > 0 else top_y

    # Portrait framing: cap top down to upper chest/shoulders (~58% of total height below head_top)
    crop_top = max(0, head_top - int(0.05 * h))
    crop_bottom = min(h, head_top + int(0.62 * h))
    crop_h = crop_bottom - crop_top
    half_w = crop_h // 2
    crop_left = max(0, head_cx - half_w)
    crop_right = crop_left + crop_h
    if crop_right > w:
        crop_right = w
        crop_left = max(0, w - crop_h)

    portrait_pil = Image.fromarray(rgba[crop_top:crop_bottom, crop_left:crop_right], mode="RGBA")
    portrait_pil = portrait_pil.resize((PORTRAIT_WIDTH, PORTRAIT_HEIGHT), Image.Resampling.LANCZOS)

    # Apply a smooth bottom fade on the bottom 20% so chest/torso blends softly into dark background
    p_arr = np.asarray(portrait_pil, dtype=np.float64).copy()
    fade_start = int(0.76 * PORTRAIT_HEIGHT)
    for y in range(fade_start, PORTRAIT_HEIGHT):
        t = (y - fade_start) / max(1, PORTRAIT_HEIGHT - fade_start)
        # Smoothstep falloff
        factor = 1.0 - (3 * t * t - 2 * t * t * t)
        p_arr[y, :, 3] *= factor
    portrait_framed = Image.fromarray(np.clip(p_arr, 0, 255).astype(np.uint8), mode="RGBA")

    # Headshot framing: cap + glasses + face + collar
    hs_top = max(0, head_top - int(0.03 * h))
    hs_bottom = min(h, head_top + int(0.43 * h))
    hs_h = hs_bottom - hs_top
    hs_half = hs_h // 2
    hs_left = max(0, head_cx - hs_half)
    hs_right = hs_left + hs_h
    if hs_right > w:
        hs_right = w
        hs_left = max(0, w - hs_h)
    headshot_raw = Image.fromarray(rgba[hs_top:hs_bottom, hs_left:hs_right], mode="RGBA")
    headshot_raw = headshot_raw.resize((HEADSHOT_SIZE, HEADSHOT_SIZE), Image.Resampling.LANCZOS)

    return portrait_framed, headshot_raw


def _render_hex_dot_portrait(
    portrait_rgba: Image.Image,
    theme: ThemePalette,
    hex_dx: float = 3.6,
    scale: int = 2,
) -> Image.Image:
    """Redraw an RGBA portrait on a crisp hexagonal dot grid with soft bloom and rim glow."""
    # Boost subtle local contrast/sharpness before sampling so glasses, eyes, and cap swoosh pop
    rgb_enh = ImageEnhance.Contrast(portrait_rgba.convert("RGB")).enhance(1.14)
    rgb_enh = ImageEnhance.Sharpness(rgb_enh).enhance(1.20)
    src = np.asarray(rgb_enh, dtype=np.float64)
    alpha = np.asarray(portrait_rgba, dtype=np.float64)[..., 3] / 255.0

    h, w, _ = src.shape
    # Face emphasis weight centered on upper-middle face region (eyes/glasses/nose/mouth)
    gy, gx = np.mgrid[0:h, 0:w]
    face_weight = np.exp(
        -(((gx - w * 0.50) / (w * 0.24)) ** 2 + ((gy - h * 0.43) / (h * 0.24)) ** 2)
    )
    themed_rgb = _theme_tint_color(src, theme, face_weight)

    # Render dots at supersampled resolution for crisp circular dots
    sh, sw = h * scale, w * scale
    canvas = np.zeros((sh, sw, 4), dtype=np.float64)

    dy = hex_dx * math.sqrt(3.0) / 2.0
    row = 0
    y = hex_dx * 0.5
    while y < h:
        x_offset = (hex_dx * 0.5) if (row % 2 == 1) else 0.0
        x = hex_dx * 0.5 + x_offset
        while x < w:
            ix = min(w - 1, max(0, int(round(x))))
            iy = min(h - 1, max(0, int(round(y))))
            a = alpha[iy, ix]
            if a > 0.08:
                col = themed_rgb[iy, ix]
                luma = (0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]) / 255.0
                # Dot radius modulated by luminance and alpha
                r = hex_dx * (0.34 + 0.22 * luma) * min(1.0, a * 1.15)
                cx_s = x * scale
                cy_s = y * scale
                r_s = r * scale

                x0 = max(0, int(math.floor(cx_s - r_s - 1)))
                x1 = min(sw, int(math.ceil(cx_s + r_s + 2)))
                y0 = max(0, int(math.floor(cy_s - r_s - 1)))
                y1 = min(sh, int(math.ceil(cy_s + r_s + 2)))
                if x1 > x0 and y1 > y0:
                    py, px = np.mgrid[y0:y1, x0:x1]
                    d = np.sqrt((px - cx_s) ** 2 + (py - cy_s) ** 2)
                    cov = np.clip(r_s + 0.65 - d, 0.0, 1.0) * a
                    # Keep highest dot contribution cleanly
                    patch_a = canvas[y0:y1, x0:x1, 3]
                    new_a = np.maximum(patch_a, cov)
                    blend = cov / np.maximum(new_a, 1e-6)
                    for ch in range(3):
                        canvas[y0:y1, x0:x1, ch] = (
                            canvas[y0:y1, x0:x1, ch] * (1.0 - blend) + col[ch] * blend
                        )
                    canvas[y0:y1, x0:x1, 3] = new_a
            x += hex_dx
        y += dy
        row += 1

    canvas[..., 3] = canvas[..., 3] * 255.0
    dots_img = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), mode="RGBA")
    dots_img = dots_img.resize((w, h), Image.Resampling.LANCZOS)

    # Soft bloom on luminous regions (restrained so facial shading remains crisp)
    dots_arr = np.asarray(dots_img, dtype=np.float64)
    luma_dots = (0.299 * dots_arr[..., 0] + 0.587 * dots_arr[..., 1] + 0.114 * dots_arr[..., 2]) / 255.0
    bloom_mask = np.clip((luma_dots - 0.52) / 0.48, 0.0, 1.0) * (dots_arr[..., 3] / 255.0)
    bloom_src = np.zeros_like(dots_arr)
    bloom_src[..., :3] = dots_arr[..., :3] * bloom_mask[..., None]
    bloom_src[..., 3] = bloom_mask * 255.0
    bloom_pil = Image.fromarray(np.clip(bloom_src, 0, 255).astype(np.uint8), mode="RGBA")
    bloom_pil = bloom_pil.filter(ImageFilter.GaussianBlur(radius=5.0))
    bloom_arr = np.asarray(bloom_pil, dtype=np.float64)

    # Subtle rim glow around silhouette edge using Lavender & Soft Blue
    mask_u8 = Image.fromarray(np.clip(alpha * 255.0, 0, 255).astype(np.uint8), mode="L")
    outer_blur = np.asarray(mask_u8.filter(ImageFilter.GaussianBlur(radius=8.5)), dtype=np.float64) / 255.0
    inner_erode = np.asarray(mask_u8.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.GaussianBlur(radius=3.5)), dtype=np.float64) / 255.0
    rim = np.clip(outer_blur - inner_erode * 0.94, 0.0, 1.0)
    # Fade rim softly at very bottom
    rim[int(0.84 * h) :, :] *= np.linspace(1.0, 0.0, h - int(0.84 * h))[:, None]

    lav = _hex_to_rgb(theme.lavender)
    sb = _hex_to_rgb(theme.soft_blue)
    rim_mix = (gy / max(1, h - 1))[..., None]
    rim_col = lav * (1.0 - rim_mix) + sb * rim_mix

    out = dots_arr.copy()
    # Add rim halo behind/around edge
    rim_alpha = rim * 0.45
    out[..., :3] = np.clip(out[..., :3] + rim_col * rim_alpha[..., None], 0, 255)
    out[..., 3] = np.clip(np.maximum(out[..., 3], rim_alpha * 200.0), 0, 255)
    # Subtle soft bloom
    out[..., :3] = np.clip(out[..., :3] + bloom_arr[..., :3] * 0.18, 0, 255)
    out[..., 3] = np.clip(np.maximum(out[..., 3], bloom_arr[..., 3] * 0.20), 0, 255)

    return Image.fromarray(out.astype(np.uint8), mode="RGBA")


def _extract_intro_dots(
    portrait_rgba: Image.Image,
    theme: ThemePalette,
    target_min: int = 6000,
    target_max: int = 9000,
) -> list[dict[str, Any]]:
    """Sample 6,000-9,000 coarser hexagonal dots (x, y, r, color) for the Hero animation."""
    rgb_enh = ImageEnhance.Contrast(portrait_rgba.convert("RGB")).enhance(1.12)
    src = np.asarray(rgb_enh, dtype=np.float64)
    alpha = np.asarray(portrait_rgba, dtype=np.float64)[..., 3] / 255.0
    h, w, _ = src.shape

    gy, gx = np.mgrid[0:h, 0:w]
    face_weight = np.exp(
        -(((gx - w * 0.50) / (w * 0.24)) ** 2 + ((gy - h * 0.43) / (h * 0.24)) ** 2)
    )
    themed_rgb = _theme_tint_color(src, theme, face_weight)

    # Search for hex spacing that yields ~7,200 dots (strictly inside [6000, 9000])
    chosen_dots: list[dict[str, Any]] = []
    for step in np.linspace(3.4, 5.2, 25):
        dy = step * math.sqrt(3.0) / 2.0
        dots: list[dict[str, Any]] = []
        row = 0
        y = step * 0.5
        while y < h:
            x_off = (step * 0.5) if (row % 2 == 1) else 0.0
            x = step * 0.5 + x_off
            while x < w:
                ix = min(w - 1, max(0, int(round(x))))
                iy = min(h - 1, max(0, int(round(y))))
                a = alpha[iy, ix]
                if a > 0.22:
                    col = themed_rgb[iy, ix]
                    luma = (0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]) / 255.0
                    r = round(step * (0.34 + 0.20 * luma), 2)
                    c_u8 = np.clip(col, 0, 255).astype(int)
                    hex_c = f"#{c_u8[0]:02X}{c_u8[1]:02X}{c_u8[2]:02X}"
                    dots.append({
                        "x": round(float(x), 1),
                        "y": round(float(y), 1),
                        "r": float(r),
                        "c": hex_c,
                    })
                x += step
            y += dy
            row += 1
        if target_min <= len(dots) <= target_max:
            chosen_dots = dots
            # Aim near ~7,200 dots if possible
            if 6800 <= len(dots) <= 7800:
                break

    if not chosen_dots:
        raise RuntimeError("Could not generate intro dots within target range [6000, 9000]")
    return chosen_dots


def process_portrait(force: bool = False) -> dict[str, Any]:
    """Run portrait pipeline if source exists and outputs are missing or force=True.

    If source photo is absent (e.g., on GitHub Actions runners) and derived assets exist,
    reuses the existing derived assets cleanly.
    """
    DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    derived_exist = (
        PORTRAIT_WEBP_PATH.is_file()
        and HEADSHOT_WEBP_PATH.is_file()
        and INTRO_DOTS_PATH.is_file()
    )
    src_path = find_source_photo()

    if derived_exist and not force:
        with INTRO_DOTS_PATH.open("r", encoding="utf-8") as fh:
            dots_data = json.load(fh)
        return {
            "status": "reused",
            "source": str(src_path) if src_path else None,
            "dot_count": len(dots_data.get("dots", [])),
        }

    if src_path is None:
        if derived_exist:
            with INTRO_DOTS_PATH.open("r", encoding="utf-8") as fh:
                dots_data = json.load(fh)
            return {
                "status": "reused",
                "source": None,
                "dot_count": len(dots_data.get("dots", [])),
            }
        raise FileNotFoundError(
            f"No source photograph found ({SOURCE_PHOTO_CANDIDATES}) and derived portrait assets are missing."
        )

    theme = ThemePalette()
    src_img = Image.open(src_path)
    rgba, _ = segment_foreground(src_img)
    portrait_framed, headshot_framed = _crop_portrait_and_headshot(rgba)

    # Render detailed hexagonal-dot portrait + soft bloom & rim glow
    hex_portrait = _render_hex_dot_portrait(portrait_framed, theme, hex_dx=3.4, scale=2)
    hex_headshot = _render_hex_dot_portrait(headshot_framed, theme, hex_dx=2.6, scale=2)

    # Save transparent RGBA WebP assets
    hex_portrait.save(PORTRAIT_WEBP_PATH, format="WEBP", quality=88, method=6)
    hex_headshot.save(HEADSHOT_WEBP_PATH, format="WEBP", quality=88, method=6)

    # Extract 6,000-9,000 coarser dots for the Hero assembly animation
    intro_dots = _extract_intro_dots(portrait_framed, theme, target_min=6000, target_max=9000)
    payload = {
        "width": PORTRAIT_WIDTH,
        "height": PORTRAIT_HEIGHT,
        "dot_count": len(intro_dots),
        "dots": intro_dots,
    }
    with INTRO_DOTS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, separators=(",", ":"))

    return {
        "status": "generated",
        "source": src_path.name,
        "dot_count": len(intro_dots),
        "portrait_bytes": PORTRAIT_WEBP_PATH.stat().st_size,
        "headshot_bytes": HEADSHOT_WEBP_PATH.stat().st_size,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Process portrait into derived WebP and dot assets.")
    parser.add_argument("--force", action="store_true", help="Force regeneration from source photo.")
    args = parser.parse_args()
    result = process_portrait(force=args.force)
    print(json.dumps(result, indent=2))
