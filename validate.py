"""Comprehensive automated & visual validation suite for Milind Bathla's GitHub profile."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from PIL import Image

from config import (
    ASSETS_DIR,
    BASE_DIR,
    GITHUB_STATS_PATH,
    HEADSHOT_WEBP_PATH,
    HISTORY_PATH,
    INTRO_DOTS_PATH,
    PORTRAIT_WEBP_PATH,
    SCREENSHOTS_DIR,
    load_profile_config,
)

MAX_SVG_BYTES = int(2.5 * 1024 * 1024)
SECRET_PATTERNS = (
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)
FORBIDDEN_SVG_TAGS = ("animate", "animatetransform", "animatemotion", "set", "script")


class ValidationReport:
    def __init__(self) -> None:
        self.passed: list[str] = []
        self.failed: list[str] = []
        self.skipped: list[str] = []

    def check(self, cond: bool, name: str, detail: str = "") -> None:
        msg = f"{name}: {detail}" if detail else name
        if cond:
            self.passed.append(msg)
        else:
            self.failed.append(msg)

    def skip(self, name: str, reason: str) -> None:
        self.skipped.append(f"{name}: {reason}")


def validate_svgs(report: ValidationReport) -> None:
    svg_files = sorted(ASSETS_DIR.glob("*.svg"))
    report.check(len(svg_files) >= 11, "SVG count", f"found {len(svg_files)} SVG files")

    for svg_path in svg_files:
        raw = svg_path.read_text(encoding="utf-8")
        size_bytes = svg_path.stat().st_size
        report.check(
            size_bytes <= MAX_SVG_BYTES,
            f"Size < 2.5MB ({svg_path.name})",
            f"{size_bytes / 1024:.1f} KB",
        )

        # Strict XML parse
        try:
            root = ET.fromstring(raw)
            report.check(True, f"Valid XML ({svg_path.name})")
        except ET.ParseError as exc:
            report.check(False, f"Valid XML ({svg_path.name})", str(exc))
            continue

        # Check forbidden tags (SMIL animate / script)
        bad_tags: list[str] = []
        for elem in root.iter():
            local = elem.tag.split("}")[-1].lower()
            if local in FORBIDDEN_SVG_TAGS:
                bad_tags.append(local)
        report.check(
            not bad_tags,
            f"No SMIL/script ({svg_path.name})",
            f"forbidden={bad_tags}" if bad_tags else "clean",
        )

        # Check no external resource URLs (ignoring standard xmlns attribute values)
        raw_no_ns = re.sub(r'xmlns(?::[A-Za-z0-9_-]+)?="[^"]*"', "", raw)
        ext_urls = re.findall(r"https?://[^\s\"'<>)]+", raw_no_ns, flags=re.IGNORECASE)
        report.check(
            not ext_urls,
            f"No external URLs ({svg_path.name})",
            f"found={ext_urls[:3]}" if ext_urls else "clean",
        )

        # Dimensions & viewBox
        w = root.attrib.get("width", "")
        h = root.attrib.get("height", "")
        vb = root.attrib.get("viewBox", "")
        is_badge = svg_path.name.startswith("badge-")
        dims_ok = bool(w and h and vb and len(vb.split()) == 4)
        if not is_badge:
            dims_ok = dims_ok and w == "1000" and vb.startswith("0 0 1000 ")
        report.check(dims_ok, f"Dimensions/viewBox ({svg_path.name})", f"{w}x{h} vb='{vb}'")

        # Accessible <title>
        title_elem = root.find("{http://www.w3.org/2000/svg}title")
        if title_elem is None:
            title_elem = root.find("title")
        report.check(
            title_elem is not None and bool((title_elem.text or "").strip()),
            f"Accessible <title> ({svg_path.name})",
            (title_elem.text or "").strip() if title_elem is not None else "missing",
        )


def validate_portrait_and_hero(report: ValidationReport) -> None:
    config = load_profile_config()

    # Check derived WebP files
    for p, label in ((PORTRAIT_WEBP_PATH, "portrait.webp"), (HEADSHOT_WEBP_PATH, "headshot.webp")):
        ok = p.is_file()
        mode = ""
        if ok:
            with Image.open(p) as im:
                mode = im.mode
                ok = im.format == "WEBP" and "A" in im.mode and im.size[0] > 0
        report.check(ok, f"Derived RGBA WebP ({label})", f"mode={mode}")

    # Check intro_dots.json count 6,000 - 9,000
    dots_ok = False
    dot_count = 0
    if INTRO_DOTS_PATH.is_file():
        dots_data = json.loads(INTRO_DOTS_PATH.read_text(encoding="utf-8"))
        dots = dots_data.get("dots", [])
        dot_count = len(dots)
        sample_valid = all(
            all(k in d for k in ("x", "y", "r", "c")) for d in dots[:20]
        )
        dots_ok = (6000 <= dot_count <= 9000) and sample_valid
    report.check(dots_ok, "Portrait intro_dots count [6000..9000]", f"count={dot_count}")

    # Check Hero SVG >= 3,000 animated circles and per-character <tspan> for name
    hero_svg = (ASSETS_DIR / "hero.svg").read_text(encoding="utf-8")
    root = ET.fromstring(hero_svg)
    ns = "{http://www.w3.org/2000/svg}"
    p_dots = [el for el in root.iter(f"{ns}circle") if "p-dot" in (el.attrib.get("class") or "")]
    report.check(len(p_dots) >= 3000, "Hero animated portrait circles >= 3000", f"count={len(p_dots)}")

    # Find name text element(s) and count <tspan> characters matching config.name
    name_chars = [ch for ch in config.name]
    all_type_tspans = [
        el for el in root.iter(f"{ns}tspan") if "type-char" in (el.attrib.get("class") or "")
    ]
    joined_typed = "".join((el.text or "") for el in all_type_tspans)
    # Count exact tspans inside the <text> element(s) whose font-weight="700" and font-size >= 22
    name_text_elems = [
        el
        for el in root.iter(f"{ns}text")
        if el.attrib.get("font-weight") == "700"
        and float(el.attrib.get("font-size", "0")) >= 22.0
    ]
    name_tspan_chars: list[str] = []
    for t_el in name_text_elems:
        for ts in t_el.findall(f"{ns}tspan"):
            name_tspan_chars.append(ts.text or "")
    # Compare ignoring extra whitespace collapse across wrapped lines
    expected_no_space = config.name.replace(" ", "")
    actual_no_space = "".join(name_tspan_chars).replace(" ", "")
    report.check(
        len(name_tspan_chars) >= len(expected_no_space) and actual_no_space == expected_no_space,
        "Hero name has one <tspan> per character",
        f"tspans={len(name_tspan_chars)} name='{''.join(name_tspan_chars)}'",
    )
    report.check(
        config.name.replace(" ", "") in joined_typed.replace(" ", ""),
        "Hero left-column typed <tspan> content matches name",
    )

    # Check .gitignore excludes original photographs and sensitive dirs
    gi_text = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("me.png", "my.jpg", ".venv/", ".env", "__pycache__/"):
        report.check(pattern in gi_text, f".gitignore contains '{pattern}'")

    # If inside a git repo, check original photos are not tracked
    if (BASE_DIR / ".git").exists():
        proc = subprocess.run(
            ["git", "ls-files", "me.png", "my.jpg"],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        report.check(not proc.stdout.strip(), "Original photo excluded from Git index")


def validate_github_data(report: ValidationReport) -> None:
    report.check(GITHUB_STATS_PATH.is_file(), "data/github_stats.json exists")
    report.check(HISTORY_PATH.is_file(), "data/history.json exists")
    if not GITHUB_STATS_PATH.is_file():
        return

    data = json.loads(GITHUB_STATS_PATH.read_text(encoding="utf-8"))
    st = data["stats"]
    about_raw = (ASSETS_DIR / "about.svg").read_text(encoding="utf-8")
    stats_raw = (ASSETS_DIR / "stats.svg").read_text(encoding="utf-8")

    # Verify stats numbers appear in stats.svg
    for key in ("total_stars", "total_forks", "followers", "public_repos_total"):
        val_str = f"{st[key]:,}"
        report.check(val_str in stats_raw, f"stats.svg reflects {key}={val_str}")
    if st["contributions_last_year"] is not None:
        c_str = f"{st['contributions_last_year']:,}"
        report.check(c_str in stats_raw, f"stats.svg reflects contributions_last_year={c_str}")

    # Verify featured repos match fetched own public non-fork repos
    featured = data.get("featured_repos", [])
    report.check(1 <= len(featured) <= 4, "Featured repo count in [1..4]", f"count={len(featured)}")
    for r in featured:
        report.check(r["name"] in about_raw, f"about.svg includes repo '{r['name']}'")
        report.check(str(r["forks"]) in about_raw, f"about.svg includes forks={r['forks']} for {r['name']}")

    # Verify no placeholder text anywhere in generated SVGs
    placeholders = ("lorem ipsum", "john doe", "placeholder", "todo:")
    for svg_p in sorted(ASSETS_DIR.glob("*.svg")):
        low = svg_p.read_text(encoding="utf-8").lower()
        hit = [ph for ph in placeholders if ph in low]
        report.check(not hit, f"No placeholders in {svg_p.name}")


def validate_readme_and_security(report: ValidationReport) -> None:
    config = load_profile_config()
    readme_path = BASE_DIR / "README.md"
    report.check(readme_path.is_file(), "README.md exists")
    readme = readme_path.read_text(encoding="utf-8")

    report.check("<script" not in readme.lower(), "README.md contains no <script>")

    # Verify all referenced images exist locally
    img_srcs = re.findall(r'src="([^"]+)"', readme) + re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme)
    report.check(len(img_srcs) >= 10, "README references all section and badge images", f"count={len(img_srcs)}")
    for rel in img_srcs:
        is_rel = not rel.startswith("http") and not rel.startswith("/")
        target = (BASE_DIR / rel).resolve()
        report.check(is_rel and target.is_file(), f"README image exists: {rel}")

    # Verify section ordering in README.md
    expected_order = [
        "assets/hero.svg",
        "assets/header-about.svg",
        "assets/about.svg",
        "assets/header-stats.svg",
        "assets/stats.svg",
        "assets/header-connect.svg",
        "assets/badge-github.svg",
        "assets/badge-linkedin.svg",
        "assets/badge-email.svg",
        "assets/footer.svg",
    ]
    positions = [readme.find(item) for item in expected_order]
    report.check(
        all(p != -1 for p in positions) and positions == sorted(positions),
        "README sections appear in intended order",
    )

    # Verify clickable Markdown links for badges
    report.check(f"]({config.github_url})" in readme, "GitHub Markdown link present")
    report.check(f"]({config.linkedin_url})" in readme, "LinkedIn Markdown link present")
    report.check(f"]({config.email_url})" in readme, "Email Markdown link present")

    # Secret scan across repo text files (excluding .venv and .git)
    leaked: list[str] = []
    for p in BASE_DIR.rglob("*"):
        if not p.is_file():
            continue
        if any(part in (".venv", ".git", "__pycache__", "screenshots") for part in p.parts):
            continue
        if p.suffix.lower() in (".webp", ".png", ".jpg", ".jpeg", ".ico"):
            continue
        try:
            content = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(content):
                leaked.append(str(p.relative_to(BASE_DIR)))
    report.check(not leaked, "No leaked credentials/tokens in repository", f"hits={leaked}")


def _capture_svg_states(page, svg_path: Path, out_prefix: str, times_ms: list[tuple[str, int]]) -> dict[str, Any]:
    """Load an SVG directly in Playwright, pause animations at exact timestamps, screenshot, and inspect bounds."""
    url = svg_path.resolve().as_uri()
    page.goto(url, wait_until="load")
    svg_box = page.locator("svg").bounding_box()
    metrics: dict[str, Any] = {"svg_box": svg_box}

    for label, ms in times_ms:
        page.evaluate(
            """(targetMs) => {
                const anims = document.getAnimations();
                for (const a of anims) {
                    a.pause();
                    a.currentTime = targetMs;
                }
            }""",
            ms,
        )
        page.wait_for_timeout(80)
        shot_path = SCREENSHOTS_DIR / f"{out_prefix}_{label}.png"
        page.locator("svg").first.screenshot(path=str(shot_path))

        if svg_path.name == "hero.svg" and label.startswith("after"):
            # Measure bounding boxes of left-column text vs portrait area
            boxes = page.evaluate(
                """() => {
                    const out = [];
                    for (const t of document.querySelectorAll('svg > g text')) {
                        const r = t.getBoundingClientRect();
                        out.push({
                            text: (t.textContent || '').slice(0, 40),
                            left: r.left,
                            right: r.right,
                            top: r.top,
                            bottom: r.bottom
                        });
                    }
                    return out;
                }"""
            )
            metrics["hero_text_boxes"] = boxes

    # For hero.svg, verify rotating phrases never overlap simultaneously across full 12s cycle
    if svg_path.name == "hero.svg":
        phrase_checks = []
        for t_ms in (500, 2000, 4500, 6000, 8500, 10000):
            vis_count = page.evaluate(
                """(targetMs) => {
                    for (const a of document.getAnimations()) {
                        a.pause();
                        a.currentTime = targetMs;
                    }
                    let active = 0;
                    for (const g of document.querySelectorAll('.phrase-slot')) {
                        const op = parseFloat(getComputedStyle(g).opacity || '0');
                        if (op > 0.05) active++;
                    }
                    return active;
                }""",
                t_ms,
            )
            phrase_checks.append((t_ms, vis_count))
        metrics["phrase_simultaneous_checks"] = phrase_checks

    return metrics


def validate_visuals(report: ValidationReport, run_stress: bool = False) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report.skip("Visual browser validation", "Playwright not installed in current Python")
        return

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1060, "height": 760}, device_scale_factor=1.5)

            # Capture Hero: before (50ms), during (1600ms), after (9000ms)
            hero_metrics = _capture_svg_states(
                page,
                ASSETS_DIR / "hero.svg",
                "hero",
                [("before_0s", 50), ("during_1.6s", 1600), ("after_9s", 9000)],
            )
            boxes = hero_metrics.get("hero_text_boxes", [])
            no_portrait_overlap = all(b["right"] <= 530.0 and b["left"] >= 0.0 and b["bottom"] <= 480.0 for b in boxes)
            report.check(
                bool(boxes) and no_portrait_overlap,
                "Hero text stays inside left column (no portrait overlap)",
                f"max_right={max((b['right'] for b in boxes), default=0):.1f}",
            )
            phrase_checks = hero_metrics.get("phrase_simultaneous_checks", [])
            report.check(
                all(cnt <= 1 for _, cnt in phrase_checks),
                "Hero rotating phrases display without overlap",
                f"checks={phrase_checks}",
            )

            # Capture About & Stats at before, during, after
            _capture_svg_states(
                page,
                ASSETS_DIR / "about.svg",
                "about",
                [("before_0s", 50), ("during_1.6s", 1600), ("after_9s", 9000)],
            )
            _capture_svg_states(
                page,
                ASSETS_DIR / "stats.svg",
                "stats",
                [("before_0s", 50), ("during_1.0s", 1000), ("after_9s", 9000)],
            )

            # Capture headers, divider, badges, footer at 9s settled state
            for name in (
                "header-about.svg",
                "header-stats.svg",
                "header-connect.svg",
                "divider.svg",
                "footer.svg",
                "badge-github.svg",
                "badge-linkedin.svg",
                "badge-email.svg",
            ):
                _capture_svg_states(
                    page,
                    ASSETS_DIR / name,
                    name.replace(".svg", ""),
                    [("after_9s", 9000)],
                )

            # Capture full preview.html at Desktop (1280x900) and Mobile (390x844)
            preview_url = (BASE_DIR / "preview.html").resolve().as_uri()
            page_desk = browser.new_page(viewport={"width": 1280, "height": 900})
            page_desk.goto(preview_url, wait_until="load")
            # Scroll down so below-the-fold SVG images activate and complete their animations
            page_desk.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page_desk.wait_for_timeout(3200)
            page_desk.evaluate("window.scrollTo(0, 0)")
            page_desk.wait_for_timeout(800)
            desk_overflow = page_desk.evaluate(
                "() => document.documentElement.scrollWidth > window.innerWidth"
            )
            page_desk.screenshot(path=str(SCREENSHOTS_DIR / "preview_desktop.png"), full_page=True)
            report.check(not desk_overflow, "Desktop preview has zero horizontal overflow")
            page_desk.close()

            page_mob = browser.new_page(viewport={"width": 390, "height": 844})
            page_mob.goto(preview_url, wait_until="load")
            page_mob.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page_mob.wait_for_timeout(3200)
            page_mob.evaluate("window.scrollTo(0, 0)")
            page_mob.wait_for_timeout(800)
            mob_overflow = page_mob.evaluate(
                "() => document.documentElement.scrollWidth > window.innerWidth"
            )
            page_mob.screenshot(path=str(SCREENSHOTS_DIR / "preview_mobile.png"), full_page=True)
            report.check(not mob_overflow, "Mobile preview (390px) has zero horizontal overflow")
            page_mob.close()

            # Optional stress test with longer name and longer role line
            if run_stress:
                from build import build_all

                os.environ["PROFILE_NAME_OVERRIDE"] = "Milind Chandrasekhar Bathla"
                os.environ["PROFILE_ROLE_OVERRIDE"] = (
                    "Senior Full-Stack Software Developer & Autonomous Agentic AI Systems Architect"
                )
                stress_page = browser.new_page(viewport={"width": 1060, "height": 760}, device_scale_factor=1.5)
                try:
                    build_all(force_portrait=False, use_cache=True)
                    stress_hero = _capture_svg_states(
                        stress_page,
                        ASSETS_DIR / "hero.svg",
                        "stress_hero",
                        [("after_9s", 9000)],
                    )
                    _capture_svg_states(
                        stress_page,
                        ASSETS_DIR / "about.svg",
                        "stress_about",
                        [("after_9s", 9000)],
                    )
                    s_boxes = stress_hero.get("hero_text_boxes", [])
                    s_ok = all(b["right"] <= 530.0 and b["bottom"] <= 480.0 for b in s_boxes)
                    report.check(
                        bool(s_boxes) and s_ok,
                        "Long name & role stress test fits without portrait overlap",
                        f"max_right={max((b['right'] for b in s_boxes), default=0):.1f}",
                    )
                finally:
                    stress_page.close()
                    os.environ.pop("PROFILE_NAME_OVERRIDE", None)
                    os.environ.pop("PROFILE_ROLE_OVERRIDE", None)
                    build_all(force_portrait=False, use_cache=True)
        finally:
            browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate generated GitHub profile assets.")
    parser.add_argument("--visual", action="store_true", help="Run Playwright screenshot & layout validation.")
    parser.add_argument("--stress-test", action="store_true", help="Also test long name & role wrapping (with --visual).")
    args = parser.parse_args()

    report = ValidationReport()
    validate_svgs(report)
    validate_portrait_and_hero(report)
    validate_github_data(report)
    validate_readme_and_security(report)
    if args.visual:
        validate_visuals(report, run_stress=args.stress_test)
    else:
        report.skip("Visual browser checks", "pass --visual to run Playwright checks")

    out = {
        "passed_count": len(report.passed),
        "failed_count": len(report.failed),
        "skipped_count": len(report.skipped),
        "failed": report.failed,
        "skipped": report.skipped,
        "passed": report.passed,
    }
    print(json.dumps(out, indent=2))
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
