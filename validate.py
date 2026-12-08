"""Comprehensive automated & visual validation suite for Milind Bathla's refined GitHub profile."""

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
    HERO_HEIGHT,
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
AI_SLOGAN_PHRASES = (
    "turning ideas into intelligent systems",
    "building intelligent systems",
    "engineering scalable solutions",
    "passionate about innovation",
    "turning ideas into reality",
    "building the future",
    "cutting-edge",
    "transforming the digital landscape",
    "engineering tomorrow",
    "leveraging technology",
)
REMOVED_OBSOLETE_SVGS = (
    "about.svg",
    "header-about.svg",
    "header-stats.svg",
    "header-connect.svg",
    "divider.svg",
    "footer.svg",
    "badge-github.svg",
    "badge-linkedin.svg",
    "badge-email.svg",
)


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
    expected = {"hero.svg", "stats.svg"}
    actual = {p.name for p in svg_files}
    report.check(actual == expected, "Only refined SVGs present", f"found={sorted(actual)}")

    for obsolete in REMOVED_OBSOLETE_SVGS:
        report.check(not (ASSETS_DIR / obsolete).exists(), f"Removed obsolete SVG: {obsolete}")

    for svg_path in svg_files:
        raw = svg_path.read_text(encoding="utf-8")
        size_bytes = svg_path.stat().st_size
        report.check(
            size_bytes <= MAX_SVG_BYTES,
            f"Size < 2.5MB ({svg_path.name})",
            f"{size_bytes / 1024:.1f} KB",
        )

        try:
            root = ET.fromstring(raw)
            report.check(True, f"Valid XML ({svg_path.name})")
        except ET.ParseError as exc:
            report.check(False, f"Valid XML ({svg_path.name})", str(exc))
            continue

        bad_tags = [
            elem.tag.split("}")[-1].lower()
            for elem in root.iter()
            if elem.tag.split("}")[-1].lower() in FORBIDDEN_SVG_TAGS
        ]
        report.check(not bad_tags, f"No SMIL/script ({svg_path.name})", "clean" if not bad_tags else str(bad_tags))

        raw_no_ns = re.sub(r'xmlns(?::[A-Za-z0-9_-]+)?="[^"]*"', "", raw)
        ext_urls = re.findall(r"https?://[^\s\"'<>)]+", raw_no_ns, flags=re.IGNORECASE)
        report.check(not ext_urls, f"No external URLs ({svg_path.name})", "clean" if not ext_urls else str(ext_urls[:3]))

        w = root.attrib.get("width", "")
        h = root.attrib.get("height", "")
        vb = root.attrib.get("viewBox", "")
        dims_ok = bool(w == "1000" and h and vb.startswith("0 0 1000 ") and len(vb.split()) == 4)
        report.check(dims_ok, f"Dimensions/viewBox ({svg_path.name})", f"{w}x{h} vb='{vb}'")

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

    for p, label in ((PORTRAIT_WEBP_PATH, "portrait.webp"), (HEADSHOT_WEBP_PATH, "headshot.webp")):
        ok = p.is_file()
        mode = ""
        if ok:
            with Image.open(p) as im:
                mode = im.mode
                ok = im.format == "WEBP" and "A" in im.mode and im.size[0] > 0
        report.check(ok, f"Derived RGBA WebP ({label})", f"mode={mode}")

    dots_ok = False
    dot_count = 0
    if INTRO_DOTS_PATH.is_file():
        dots_data = json.loads(INTRO_DOTS_PATH.read_text(encoding="utf-8"))
        dots = dots_data.get("dots", [])
        dot_count = len(dots)
        dots_ok = (6000 <= dot_count <= 9000) and all(all(k in d for k in ("x", "y", "r", "c")) for d in dots[:20])
    report.check(dots_ok, "Portrait intro_dots count [6000..9000]", f"count={dot_count}")

    hero_svg = (ASSETS_DIR / "hero.svg").read_text(encoding="utf-8")
    root = ET.fromstring(hero_svg)
    ns = "{http://www.w3.org/2000/svg}"
    p_dots = [el for el in root.iter(f"{ns}circle") if "p-dot" in (el.attrib.get("class") or "")]
    report.check(len(p_dots) >= 3000, "Hero animated portrait circles >= 3000", f"count={len(p_dots)}")

    name_text_elems = [
        el
        for el in root.iter(f"{ns}text")
        if el.attrib.get("font-weight") == "700" and float(el.attrib.get("font-size", "0")) >= 22.0
    ]
    name_tspan_chars: list[str] = []
    for t_el in name_text_elems:
        for ts in t_el.findall(f"{ns}tspan"):
            name_tspan_chars.append(ts.text or "")
    expected_no_space = config.name.replace(" ", "")
    actual_no_space = "".join(name_tspan_chars).replace(" ", "")
    report.check(
        len(name_tspan_chars) >= len(expected_no_space) and actual_no_space == expected_no_space,
        "Hero name has one <tspan> per character",
        f"tspans={len(name_tspan_chars)} name='{''.join(name_tspan_chars)}'",
    )

    report.check(config.education_line in hero_svg, "Hero includes factual education line")
    report.check(
        all(topic in hero_svg for topic in config.phrases),
        "Hero includes technical topics (Software Engineering, Agentic AI, System Design)",
    )
    report.check("light-sweep" not in hero_svg, "Hero artificial light sweep removed")

    gi_text = (BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("me.png", "my.jpg", ".venv/", ".env", "__pycache__/", "screenshots/"):
        report.check(pattern in gi_text, f".gitignore contains '{pattern}'")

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
    stats_raw = (ASSETS_DIR / "stats.svg").read_text(encoding="utf-8")
    readme_raw = (BASE_DIR / "README.md").read_text(encoding="utf-8")

    report.check(f"{st['public_repos_total']:,}" in stats_raw, f"stats.svg reflects public_repos_total={st['public_repos_total']}")
    if st["contributions_last_year"] is not None:
        c_str = f"{st['contributions_last_year']:,}"
        report.check(c_str in stats_raw, f"stats.svg reflects contributions_last_year={c_str}")
    if int(st.get("total_stars", 0)) == 0:
        report.check("Stars Across Repositories" not in stats_raw, "Empty stars chart removed from stats.svg")
        report.check("Total Stars" not in stats_raw, "Zero-value stars card removed from stats.svg")

    featured = data.get("featured_repos", [])
    report.check(1 <= len(featured) <= 4, "Featured repo count in [1..4]", f"count={len(featured)}")
    for r in featured:
        report.check(r["name"] in readme_raw, f"README includes repo '{r['name']}'")
        report.check(r["url"] in readme_raw, f"README includes clickable link for '{r['name']}'")

    # Check absence of AI slogans / generic placeholders across README and SVGs
    for target_name, content in (
        ("README.md", readme_raw),
        ("hero.svg", (ASSETS_DIR / "hero.svg").read_text(encoding="utf-8")),
        ("stats.svg", stats_raw),
    ):
        low = content.lower()
        hits = [ph for ph in AI_SLOGAN_PHRASES if ph in low]
        report.check(not hits, f"No AI-generated slogans in {target_name}", f"hits={hits}" if hits else "clean")


def validate_readme_and_security(report: ValidationReport) -> None:
    config = load_profile_config()
    readme_path = BASE_DIR / "README.md"
    report.check(readme_path.is_file(), "README.md exists")
    readme = readme_path.read_text(encoding="utf-8")

    report.check("<script" not in readme.lower(), "README.md contains no <script>")
    report.check(config.about_summary in readme, "README contains exact factual About statement")

    img_srcs = re.findall(r'src="([^"]+)"', readme) + re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme)
    report.check(len(img_srcs) == 2, "README references only hero.svg and stats.svg", f"count={len(img_srcs)}")
    for rel in img_srcs:
        is_rel = not rel.startswith("http") and not rel.startswith("/")
        target = (BASE_DIR / rel).resolve()
        report.check(is_rel and target.is_file(), f"README image exists: {rel}")

    expected_order = [
        "assets/hero.svg",
        "## About",
        "## Featured Projects",
        "## GitHub Activity",
        "assets/stats.svg",
        "## Contact",
    ]
    positions = [readme.find(item) for item in expected_order]
    report.check(
        all(p != -1 for p in positions) and positions == sorted(positions),
        "README sections appear in intended order",
    )

    report.check(f"]({config.github_url})" in readme, "GitHub contact link present")
    report.check(f"]({config.linkedin_url})" in readme, "LinkedIn contact link present")
    report.check(f"]({config.email_url})" in readme, "Email contact link present")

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
    url = svg_path.resolve().as_uri()
    page.goto(url, wait_until="load")
    metrics: dict[str, Any] = {}

    for label, ms in times_ms:
        page.evaluate(
            """(targetMs) => {
                for (const a of document.getAnimations()) {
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

    if svg_path.name == "hero.svg":
        phrase_checks = []
        for t_ms in (500, 1800, 4200, 5600, 8000, 9500):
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

            hero_metrics = _capture_svg_states(
                page,
                ASSETS_DIR / "hero.svg",
                "hero",
                [
                    ("t0_0s", 0),
                    ("t1_0s", 1000),
                    ("t1_8s", 1800),
                    ("t2_5s", 2500),
                    ("t2_9s", 2900),
                    ("t3_45s", 3450),
                    ("t4_0s", 4000),
                    ("t4_8s", 4800),
                    ("after_7s", 7000),
                ],
            )

            # Record real-time WebM video through all stages (0-7s+)
            video_ctx = browser.new_context(
                viewport={"width": 1020, "height": 470},
                record_video_dir=str(SCREENSHOTS_DIR),
                record_video_size={"width": 1020, "height": 470},
            )
            vpage = video_ctx.new_page()
            vpage.goto((ASSETS_DIR / "hero.svg").resolve().as_uri(), wait_until="load")
            for _ in range(32):
                cur_ms = vpage.evaluate(
                    "() => { const el = document.querySelector('.portrait-detail'); return (el && el.getAnimations()[0]) ? (el.getAnimations()[0].currentTime || 0) : 0; }"
                )
                if cur_ms >= 7200:
                    break
                vpage.wait_for_timeout(350)
            vpage.wait_for_timeout(400)
            video_obj = vpage.video
            video_ctx.close()
            if video_obj is not None:
                raw_vid = Path(video_obj.path())
                target_vid = SCREENSHOTS_DIR / "hero_morph.webm"
                if target_vid.exists():
                    target_vid.unlink()
                raw_vid.rename(target_vid)
            report.check((SCREENSHOTS_DIR / "hero_morph.webm").is_file(), "Hero animation WebM recorded")
            boxes = hero_metrics.get("hero_text_boxes", [])
            no_portrait_overlap = all(
                b["right"] <= 532.0 and b["left"] >= 0.0 and b["bottom"] <= HERO_HEIGHT for b in boxes
            )
            report.check(
                bool(boxes) and no_portrait_overlap,
                "Hero text stays inside left column (no portrait overlap)",
                f"max_right={max((b['right'] for b in boxes), default=0):.1f}",
            )
            phrase_checks = hero_metrics.get("phrase_simultaneous_checks", [])
            report.check(
                all(cnt <= 1 for _, cnt in phrase_checks),
                "Hero rotating technical topics display without overlap",
                f"checks={phrase_checks}",
            )

            _capture_svg_states(
                page,
                ASSETS_DIR / "stats.svg",
                "stats",
                [("before_0s", 50), ("after_9s", 9000)],
            )

            preview_url = (BASE_DIR / "preview.html").resolve().as_uri()
            page_desk = browser.new_page(viewport={"width": 1280, "height": 900})
            page_desk.goto(preview_url, wait_until="load")
            page_desk.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page_desk.wait_for_timeout(4800)
            page_desk.evaluate("window.scrollTo(0, 0)")
            page_desk.wait_for_timeout(3200)
            desk_overflow = page_desk.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            page_desk.screenshot(path=str(SCREENSHOTS_DIR / "preview_desktop.png"), full_page=True)
            report.check(not desk_overflow, "Desktop preview has zero horizontal overflow")
            page_desk.close()

            page_mob = browser.new_page(viewport={"width": 390, "height": 844})
            page_mob.goto(preview_url, wait_until="load")
            page_mob.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page_mob.wait_for_timeout(3200)
            page_mob.evaluate("window.scrollTo(0, 0)")
            page_mob.wait_for_timeout(800)
            mob_overflow = page_mob.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            page_mob.screenshot(path=str(SCREENSHOTS_DIR / "preview_mobile.png"), full_page=True)
            report.check(not mob_overflow, "Mobile preview (390px) has zero horizontal overflow")
            page_mob.close()

            if run_stress:
                from build import build_all

                os.environ["PROFILE_NAME_OVERRIDE"] = "Milind Chandrasekhar Bathla"
                os.environ["PROFILE_EDUCATION_OVERRIDE"] = (
                    "Mechanical Engineering & Computational Systems Undergraduate, IIT Kanpur"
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
                    s_boxes = stress_hero.get("hero_text_boxes", [])
                    s_ok = all(b["right"] <= 532.0 and b["bottom"] <= HERO_HEIGHT for b in s_boxes)
                    report.check(
                        bool(s_boxes) and s_ok,
                        "Long name & education stress test fits without portrait overlap",
                        f"max_right={max((b['right'] for b in s_boxes), default=0):.1f}",
                    )
                finally:
                    stress_page.close()
                    os.environ.pop("PROFILE_NAME_OVERRIDE", None)
                    os.environ.pop("PROFILE_EDUCATION_OVERRIDE", None)
                    build_all(force_portrait=False, use_cache=True)
        finally:
            browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate generated GitHub profile assets.")
    parser.add_argument("--visual", action="store_true", help="Run Playwright screenshot & layout validation.")
    parser.add_argument("--stress-test", action="store_true", help="Also test long name & education wrapping.")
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
