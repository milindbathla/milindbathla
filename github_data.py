"""Fetch real GitHub profile statistics, substance-ranked projects, languages, and snapshots.

Prefers the GitHub GraphQL API using GITHUB_TOKEN, GH_TOKEN, or `gh auth token`.
Falls back gracefully to the public GitHub REST API when unauthenticated.
Never fabricates, interpolates, or estimates unavailable data.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from config import DATA_DIR, GITHUB_STATS_PATH, HISTORY_PATH

GRAPHQL_URL = "https://api.github.com/graphql"
REST_BASE = "https://api.github.com"

# Factual technology markers checked strictly against each repository's real README & language bytes
KNOWN_TECH_PATTERNS: tuple[tuple[str, str], ...] = (
    ("C++20", r"\bc\+\+20\b"),
    ("C++17", r"\bc\+\+17\b"),
    ("Rust", r"\brust\b|cargo\.toml"),
    ("TypeScript", r"\btypescript\b"),
    ("Python", r"\bpython\b"),
    ("FastAPI", r"\bfastapi\b"),
    ("LangGraph", r"\blanggraph\b"),
    ("LangChain", r"\blangchain\b"),
    ("FastMCP", r"\bfastmcp\b"),
    ("MCP", r"\bmodel context protocol\b|\bmcp\b"),
    ("React", r"\breact\b"),
    ("Express", r"\bexpress\b"),
    ("WebSockets", r"\bwebsocket"),
    ("SSE", r"\bsse\b|server-sent events"),
    ("SQLite", r"\bsqlite\b"),
    ("WASM OCR", r"\bocr\b.*\bwebassembly\b|\bwebassembly\b.*\bocr\b|\blocal ocr\b"),
    ("XSD", r"\bxsd\b"),
    ("CMake", r"\bcmake\b"),
    ("Streamlit", r"\bstreamlit\b"),
)

SYSTEM_ENGINEERING_SIGNALS: tuple[str, ...] = (
    "fastapi",
    "langgraph",
    "langchain",
    "fastmcp",
    "model context protocol",
    "shared-memory",
    "websocket",
    "express",
    "react",
    "cmake",
    "rust",
    "c++17",
    "c++20",
    "sqlite",
    "xsd",
    "ocr",
    "sandbox",
    "pytest",
    "vitest",
    "sse",
)

COURSEWORK_OR_META_REPOS = frozenset({
    "plot-theory",
    "bcs-recruitment-tasks",
    "cerebral_cinema_summerproject",
})


def _get_token() -> tuple[str | None, str]:
    """Obtain GitHub token from env or gh CLI without ever logging it."""
    for env_key in ("GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val, f"env:{env_key}"
    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        tok = proc.stdout.strip()
        if proc.returncode == 0 and tok:
            return tok, "gh_cli"
    except (OSError, subprocess.SubprocessError):
        pass
    return None, "unauthenticated"


def _headers(token: str | None) -> dict[str, str]:
    hdrs = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "milindbathla-profile-builder",
    }
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    return hdrs


def _request_with_checks(
    method: str,
    url: str,
    headers: dict[str, str],
    **kwargs: Any,
) -> requests.Response:
    resp = requests.request(method, url, headers=headers, timeout=25, **kwargs)
    if resp.status_code in (403, 429) and resp.headers.get("X-RateLimit-Remaining") == "0":
        reset_ts = resp.headers.get("X-RateLimit-Reset", "")
        raise RuntimeError(f"GitHub API rate limit exceeded (reset={reset_ts}).")
    if resp.status_code == 401:
        raise PermissionError("GitHub API authentication failed (HTTP 401).")
    resp.raise_for_status()
    return resp


def _graphql(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    resp = _request_with_checks(
        "POST",
        GRAPHQL_URL,
        _headers(token),
        json={"query": query, "variables": variables},
    )
    payload = resp.json()
    if payload.get("errors"):
        msgs = "; ".join(err.get("message", "GraphQL error") for err in payload["errors"])
        raise RuntimeError(f"GitHub GraphQL error: {msgs}")
    return payload["data"]


def _rest_paginated(url: str, headers: dict[str, str]) -> list[Any]:
    items: list[Any] = []
    next_url: str | None = url
    while next_url:
        resp = _request_with_checks("GET", next_url, headers)
        data = resp.json()
        if isinstance(data, list):
            items.extend(data)
        else:
            break
        next_url = None
        link_hdr = resp.headers.get("Link", "")
        for part in link_hdr.split(","):
            if 'rel="next"' in part:
                m = re.search(r"<([^>]+)>", part)
                if m:
                    next_url = m.group(1)
                break
    return items


def _clean_markdown_line(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_~]+", "", text)
    # Strip emoji/pictograph noise
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _truncate_sentence(text: str, max_len: int = 360) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1]
    if ";" in cut and cut.rfind(";") > len(cut) * 0.45:
        cut = cut.rsplit(";", 1)[0]
    elif "," in cut and cut.rfind(",") > len(cut) * 0.60:
        cut = cut.rsplit(",", 1)[0]
    elif " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "."


def _fetch_readme_and_contents(
    username: str,
    repo_name: str,
    headers: dict[str, str],
) -> tuple[str, list[str]]:
    """Fetch decoded README.md text and top-level file/dir names for a repository."""
    md_text = ""
    top_names: list[str] = []
    try:
        resp = requests.get(
            f"{REST_BASE}/repos/{username}/{repo_name}/readme",
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200:
            content_b64 = resp.json().get("content", "")
            if content_b64:
                md_text = base64.b64decode(content_b64).decode("utf-8", errors="replace")
    except requests.RequestException:
        pass

    try:
        resp = requests.get(
            f"{REST_BASE}/repos/{username}/{repo_name}/contents",
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200 and isinstance(resp.json(), list):
            top_names = [item.get("name", "") for item in resp.json() if item.get("name")]
    except requests.RequestException:
        pass

    return md_text, top_names


STOP_SECTIONS = (
    "quick start",
    "prerequisites",
    "setup",
    "installation",
    "getting started",
    "running",
    "testing",
    "unit tests",
    "roadmap",
    "limitations",
    "security",
    "authors",
    "license",
    "ai agent",
    "multi-business",
    "external apis",
    "technology stack",
)


def _extract_factual_summary(
    md_text: str,
    top_names: list[str],
    repo_name: str,
    raw_description: str,
) -> str:
    """Build a concise, factual summary grounded in the overview of repository README or structure."""
    if md_text:
        lines = md_text.splitlines()
        in_code = False
        current_section = ""
        candidates: list[tuple[int, int, str]] = []
        para_buf: list[str] = []
        intro_bullets: list[str] = []

        preferred_sections = (
            "executive summary",
            "overview",
            "solution",
            "architecture",
            "about",
            "summary",
            "description",
        )
        tech_terms = (
            "mcp", "fastapi", "langgraph", "c++", "rust", "react", "typescript",
            "express", "ocr", "xsd", "sqlite", "websocket", "sandbox", "api", "leet",
        )

        def flush_para(line_idx: int) -> None:
            if not para_buf:
                return
            raw = " ".join(para_buf)
            para_buf.clear()
            cleaned = _clean_markdown_line(raw)
            if len(cleaned) < 50:
                return
            low = cleaned.lower()
            if (
                low.startswith("table of contents")
                or low.startswith("built for ")
                or low.startswith("phase ")
                or low.startswith("see architecture")
                or low.startswith("this repository contains")
                or low.startswith("the frontend node_modules")
                or "status: not production-verified" in low
                or low.startswith("requirements:")
                or low.endswith(":")
            ):
                return
            sents = re.split(r"(?<=[.!?])\s+", cleaned)
            summary = sents[0]
            if len(summary) < 55:
                return
            prio = 3
            if repo_name.lower() in summary.lower() and any(t in summary.lower() for t in tech_terms):
                prio = 0
            elif any(t in summary.lower() for t in tech_terms) and current_section in ("", *preferred_sections):
                prio = 1
            elif repo_name.lower() in summary.lower() and "roadmap" not in low:
                prio = 1
            elif any(sec in current_section for sec in preferred_sections):
                prio = 2
            elif current_section == "":
                prio = 2
            candidates.append((prio, line_idx, summary))

        for line_idx, line in enumerate(lines):
            s = line.strip()
            if s.startswith("```"):
                flush_para(line_idx)
                in_code = not in_code
                continue
            if in_code:
                continue
            if not s or s.startswith("---") or s.startswith("==="):
                flush_para(line_idx)
                continue
            if s.startswith("#"):
                flush_para(line_idx)
                if s.startswith("##"):
                    current_section = _clean_markdown_line(s.lstrip("#")).lower()
                    if any(stop in current_section for stop in STOP_SECTIONS):
                        break
                else:
                    current_section = ""
                continue
            if s.startswith("[![") or s.startswith("![") or s.startswith("<") or s.startswith("|"):
                flush_para(line_idx)
                continue
            if s.startswith(">"):
                flush_para(line_idx)
                continue
            if current_section in ("", "overview", "architecture", "system architecture", "executive summary", "solution"):
                m_num = re.match(r"^\d+\.\s+(.+)$", s)
                m_comp = re.match(r"^-\s+(`[^`]+`\s*[-—:].+)$", s)
                if m_num or m_comp:
                    flush_para(line_idx)
                    raw_b = (m_num or m_comp).group(1)
                    btxt = _clean_markdown_line(raw_b).rstrip(";.")
                    if len(btxt) >= 12 and "http" not in btxt.lower():
                        intro_bullets.append(btxt)
                    continue
                if s.startswith("- ") and ":" in s and any(t in s.lower() for t in tech_terms):
                    flush_para(line_idx)
                    btxt = _clean_markdown_line(s[2:]).rstrip(";.")
                    if ":" in btxt:
                        btxt = btxt.split(":", 1)[1].strip()
                    if len(btxt) >= 40:
                        candidates.append((1, line_idx, btxt if btxt.endswith(".") else btxt + "."))
                    continue
            if s.startswith("- ") or s.startswith("* ") or re.match(r"^\d+\.\s", s):
                flush_para(line_idx)
                continue
            para_buf.append(s)

        flush_para(len(lines))

        if intro_bullets and len(intro_bullets) >= 2:
            items: list[str] = []
            for idx_b, b in enumerate(intro_bullets[:5]):
                # Compact long parenthetical examples inside multi-step bullet summaries
                b_compact = re.sub(r"\s*\([^)]{18,}\)", "", b).strip()
                b_clean = re.sub(
                    r"^([A-Za-z0-9_.-]+)/\s*-\s*",
                    lambda m: f"{m.group(1).capitalize()}: ",
                    b_compact,
                )
                if idx_b == 0 and len(b_clean) > 1:
                    b_clean = b_clean[0].upper() + b_clean[1:]
                elif idx_b > 0 and len(b_clean) > 1 and not b_clean.startswith(("NetCHB", "C++", "Rust", "React", "Backend", "Frontend")):
                    b_clean = b_clean[0].lower() + b_clean[1:]
                items.append(b_clean)
            if len(items) == 2 and all(":" in it for it in items):
                # e.g. MarketXray two-component summary -> clean single sentence
                comp_parts = [it.split(":", 1)[1].strip() for it in items]
                joined = f"Combines a {comp_parts[0]} with a {comp_parts[1]}."
            else:
                joined = "; ".join(items) + "."
            return _truncate_sentence(joined, max_len=380)

        if candidates:
            candidates.sort(key=lambda item: (item[0], item[1]))
            best = re.sub(r"\s*\([^)]{24,}\)", "", candidates[0][2]).strip()
            return _truncate_sentence(best, max_len=380)

    if raw_description:
        return _truncate_sentence(raw_description, max_len=215)

    meaningful = [n for n in top_names if not n.startswith(".")][:5]
    if meaningful:
        return _truncate_sentence(f"Repository containing {', '.join(meaningful)}.", max_len=215)
    return "No description provided."


def _extract_technologies(
    repo: dict[str, Any],
    md_text: str,
) -> list[str]:
    """Extract verified primary technologies from GitHub languages and README overview text."""
    techs: list[str] = []
    # Restrict README keyword scan to before setup/prerequisites boilerplate so test/Node notes don't pollute tags
    overview_end = len(md_text)
    for marker in ("## Quick start", "## Prerequisites", "## Setup", "## Installation"):
        idx = md_text.find(marker)
        if idx != -1:
            overview_end = min(overview_end, idx)
    md_low = md_text[:overview_end].lower()

    for label, pat in KNOWN_TECH_PATTERNS:
        if re.search(pat, md_low, flags=re.IGNORECASE):
            if label not in techs:
                techs.append(label)

    # Supplement with top GitHub language bytes (excluding generic markup/shell noise unless primary)
    edges = (repo.get("languages") or {}).get("edges", [])
    total_lang_bytes = sum(int(e["size"]) for e in edges) or 1
    for edge in edges:
        lname = edge["node"]["name"]
        frac = int(edge["size"]) / total_lang_bytes
        if lname in ("CSS", "HTML", "PowerShell", "Shell", "Makefile") and len(techs) >= 2:
            continue
        if lname == "C++" and any(t.startswith("C++") for t in techs):
            continue
        if lname not in techs and (frac >= 0.08 or not techs):
            techs.append(lname)

    return techs[:5]


def _substance_score(
    repo: dict[str, Any],
    md_text: str,
    top_names: list[str],
) -> tuple[float, bool]:
    """Score a public non-fork repository by technical substance rather than stars alone."""
    name_low = repo["name"].lower()
    if name_low in COURSEWORK_OR_META_REPOS:
        return (-100.0, False)

    score = 0.0
    md_low = md_text.lower()

    # Signal from verified systems/backend/agentic/engineering architecture in README
    signal_hits = sum(1 for kw in SYSTEM_ENGINEERING_SIGNALS if kw in md_low)
    score += signal_hits * 8.0

    # Language diversity (excluding HTML/CSS static bundle inflation)
    edges = (repo.get("languages") or {}).get("edges", [])
    code_langs = [
        e["node"]["name"]
        for e in edges
        if e["node"]["name"] not in ("HTML", "CSS", "Jupyter Notebook") and int(e["size"]) >= 5000
    ]
    score += len(code_langs) * 10.0

    # Presence of backend/src/tests structure
    lower_names = {n.lower() for n in top_names}
    for folder in ("backend", "frontend", "src", "tests", "services", "agents"):
        if folder in lower_names:
            score += 6.0

    # README depth (well-documented engineering repos)
    if len(md_text) > 800:
        score += 8.0
    elif len(md_text) > 200:
        score += 4.0

    # Modest bonus for stars/forks without letting a coursework fork repo dominate
    score += min(10.0, int(repo.get("stargazerCount", 0)) * 2.0)
    score += min(6.0, int(repo.get("forkCount", 0)) * 0.2)

    return (score, True)


def _fetch_via_graphql(username: str, token: str) -> dict[str, Any]:
    repo_query = """
    query($login: String!, $cursor: String) {
      user(login: $login) {
        login
        name
        followers { totalCount }
        allPublicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) {
          totalCount
        }
        ownPublicRepos: repositories(
          first: 100
          after: $cursor
          ownerAffiliations: OWNER
          isFork: false
          privacy: PUBLIC
        ) {
          totalCount
          pageInfo { hasNextPage endCursor }
          nodes {
            name
            url
            description
            stargazerCount
            forkCount
            updatedAt
            primaryLanguage { name }
            languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
            forks(first: 100, orderBy: {field: CREATED_AT, direction: ASC}) {
              totalCount
              pageInfo { hasNextPage endCursor }
              nodes { createdAt }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """

    forks_page_query = """
    query($owner: String!, $name: String!, $cursor: String!) {
      repository(owner: $owner, name: $name) {
        forks(first: 100, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
          pageInfo { hasNextPage endCursor }
          nodes { createdAt }
        }
      }
    }
    """

    repos: list[dict[str, Any]] = []
    cursor: str | None = None
    user_meta: dict[str, Any] = {}

    while True:
        data = _graphql(repo_query, {"login": username, "cursor": cursor}, token)
        u = data["user"]
        if u is None:
            raise RuntimeError(f"GitHub user '{username}' not found.")
        if not user_meta:
            user_meta = {
                "followers": u["followers"]["totalCount"],
                "all_public_repos": u["allPublicRepos"]["totalCount"],
                "own_public_repos": u["ownPublicRepos"]["totalCount"],
                "contributions": u["contributionsCollection"]["contributionCalendar"],
            }
        own_conn = u["ownPublicRepos"]
        for node in own_conn["nodes"]:
            fork_dates = [fn["createdAt"] for fn in node["forks"]["nodes"] if fn.get("createdAt")]
            f_page = node["forks"]["pageInfo"]
            f_cursor = f_page["endCursor"]
            while f_page["hasNextPage"] and f_cursor:
                fdata = _graphql(
                    forks_page_query,
                    {"owner": username, "name": node["name"], "cursor": f_cursor},
                    token,
                )
                f_conn = fdata["repository"]["forks"]
                fork_dates.extend(
                    fn["createdAt"] for fn in f_conn["nodes"] if fn.get("createdAt")
                )
                f_page = f_conn["pageInfo"]
                f_cursor = f_page["endCursor"]
            node["all_fork_dates"] = fork_dates
            repos.append(node)
        pinfo = own_conn["pageInfo"]
        if not pinfo["hasNextPage"]:
            break
        cursor = pinfo["endCursor"]

    return {
        "api_mode": "graphql",
        "user_meta": user_meta,
        "repos": repos,
    }


def _fetch_via_rest(username: str, headers: dict[str, str]) -> dict[str, Any]:
    user_resp = _request_with_checks("GET", f"{REST_BASE}/users/{username}", headers).json()
    raw_repos = _rest_paginated(f"{REST_BASE}/users/{username}/repos?per_page=100&type=owner", headers)
    all_public_count = len([r for r in raw_repos if not r.get("private")])
    own_repos = [r for r in raw_repos if not r.get("fork") and not r.get("private")]

    repos: list[dict[str, Any]] = []
    for r in own_repos:
        langs_dict = _request_with_checks(
            "GET",
            f"{REST_BASE}/repos/{username}/{r['name']}/languages",
            headers,
        ).json()
        fork_dates: list[str] = []
        if r.get("forks_count", 0) > 0:
            forks_raw = _rest_paginated(
                f"{REST_BASE}/repos/{username}/{r['name']}/forks?per_page=100&sort=oldest",
                headers,
            )
            fork_dates = [f["created_at"] for f in forks_raw if f.get("created_at")]
        repos.append({
            "name": r["name"],
            "url": r["html_url"],
            "description": r.get("description"),
            "stargazerCount": int(r.get("stargazers_count", 0)),
            "forkCount": int(r.get("forks_count", 0)),
            "updatedAt": r.get("updated_at"),
            "primaryLanguage": {"name": r["language"]} if r.get("language") else None,
            "languages": {
                "edges": [{"size": int(sz), "node": {"name": lang}} for lang, sz in langs_dict.items()]
            },
            "all_fork_dates": fork_dates,
        })

    return {
        "api_mode": "rest",
        "user_meta": {
            "followers": int(user_resp.get("followers", 0)),
            "all_public_repos": max(int(user_resp.get("public_repos", 0)), all_public_count),
            "own_public_repos": len(own_repos),
            "contributions": None,
        },
        "repos": repos,
    }


def _build_cumulative_forks_30d(
    repos: list[dict[str, Any]],
    end_date: datetime.date,
) -> tuple[list[dict[str, Any]], bool, str]:
    """Compute exact 30-day cumulative fork count series from fork creation timestamps."""
    start_date = end_date - timedelta(days=29)
    all_dates: list[datetime.date] = []
    expected_total_forks = sum(int(r.get("forkCount", 0)) for r in repos)

    for r in repos:
        for iso_ts in r.get("all_fork_dates", []):
            try:
                dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00")).date()
                all_dates.append(dt)
            except ValueError:
                pass

    if expected_total_forks > 0 and len(all_dates) == 0:
        return [], False, "Fork creation timestamps unavailable."

    baseline = sum(1 for d in all_dates if d < start_date)
    per_day: dict[datetime.date, int] = {}
    for d in all_dates:
        if start_date <= d <= end_date:
            per_day[d] = per_day.get(d, 0) + 1

    series: list[dict[str, Any]] = []
    running = baseline
    for offset in range(30):
        cur = start_date + timedelta(days=offset)
        running += per_day.get(cur, 0)
        series.append({"date": cur.isoformat(), "count": running})

    coverage_note = f"{start_date.isoformat()} to {end_date.isoformat()}"
    if len(all_dates) < expected_total_forks:
        coverage_note += f" ({len(all_dates)}/{expected_total_forks} fork timestamps)"
    return series, True, coverage_note


def _load_history() -> list[dict[str, Any]]:
    if not HISTORY_PATH.is_file():
        return []
    try:
        with HISTORY_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _update_history(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    history = _load_history()
    today_key = snapshot["date_utc"]
    entry = {
        "date_utc": today_key,
        "fetched_at": snapshot["fetched_at"],
        "total_stars": snapshot["stats"]["total_stars"],
        "total_forks": snapshot["stats"]["total_forks"],
        "followers": snapshot["stats"]["followers"],
        "public_repos_total": snapshot["stats"]["public_repos_total"],
        "own_public_repos": snapshot["stats"]["own_public_repos"],
        "contributions_last_year": snapshot["stats"]["contributions_last_year"],
    }
    by_date = {item["date_utc"]: item for item in history if "date_utc" in item}
    by_date[today_key] = entry
    updated = [by_date[k] for k in sorted(by_date.keys())]
    with HISTORY_PATH.open("w", encoding="utf-8") as fh:
        json.dump(updated, fh, indent=2)
    return updated


def fetch_and_save_github_data(username: str = "milindbathla", use_cache: bool = False) -> dict[str, Any]:
    """Fetch GitHub data, select substantive projects, update snapshots, and save JSON."""
    if use_cache and GITHUB_STATS_PATH.is_file():
        with GITHUB_STATS_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    token, auth_source = _get_token()
    headers = _headers(token)

    if token:
        try:
            raw_bundle = _fetch_via_graphql(username, token)
        except Exception:
            raw_bundle = _fetch_via_rest(username, headers)
    else:
        raw_bundle = _fetch_via_rest(username, headers)

    user_meta = raw_bundle["user_meta"]
    repos = raw_bundle["repos"]

    # Exclude profile README repo itself from project showcase candidates
    project_candidates = [r for r in repos if r["name"].lower() != username.lower()]

    scored_projects: list[tuple[float, float, dict[str, Any], str, list[str]]] = []
    for r in project_candidates:
        md_text, top_names = _fetch_readme_and_contents(username, r["name"], headers)
        score, _ = _substance_score(r, md_text, top_names)
        ts = 0.0
        if r.get("updatedAt"):
            ts = datetime.fromisoformat(r["updatedAt"].replace("Z", "+00:00")).timestamp()
        scored_projects.append((score, ts, r, md_text, top_names))

    scored_projects.sort(key=lambda item: (item[0], item[1]), reverse=True)

    featured_repos: list[dict[str, Any]] = []
    for score, _, r, md_text, top_names in scored_projects[:4]:
        raw_desc = (r.get("description") or "").strip()
        summary = _extract_factual_summary(md_text, top_names, r["name"], raw_desc)
        techs = _extract_technologies(r, md_text)
        lang_name = (r.get("primaryLanguage") or {}).get("name") or "Unknown"
        updated_iso = r.get("updatedAt") or ""
        updated_short = updated_iso[:10] if len(updated_iso) >= 10 else "Unknown"

        featured_repos.append({
            "name": r["name"],
            "url": r["url"],
            "description": summary,
            "technologies": techs,
            "language": lang_name,
            "stars": int(r.get("stargazerCount", 0)),
            "forks": int(r.get("forkCount", 0)),
            "updated_at": updated_iso,
            "updated_date": updated_short,
            "substance_score": round(score, 1),
        })

    # Aggregate language bytes across all own public non-fork repos
    lang_bytes: dict[str, int] = {}
    for r in repos:
        for edge in (r.get("languages") or {}).get("edges", []):
            lname = edge["node"]["name"]
            sz = int(edge["size"])
            lang_bytes[lname] = lang_bytes.get(lname, 0) + sz
    languages_sorted = sorted(
        [{"name": k, "bytes": v} for k, v in lang_bytes.items() if v > 0],
        key=lambda x: x["bytes"],
        reverse=True,
    )

    star_repos = sorted(
        [
            {"name": r["name"], "stars": int(r.get("stargazerCount", 0))}
            for r in repos
            if int(r.get("stargazerCount", 0)) > 0
        ],
        key=lambda x: x["stars"],
        reverse=True,
    )

    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repos)
    total_forks = sum(int(r.get("forkCount", 0)) for r in repos)

    now_utc = datetime.now(timezone.utc)
    today_date = now_utc.date()

    contrib_cal = user_meta.get("contributions")
    if contrib_cal and contrib_cal.get("weeks"):
        all_days: list[dict[str, Any]] = []
        for wk in contrib_cal["weeks"]:
            for d in wk.get("contributionDays", []):
                all_days.append({"date": d["date"], "count": int(d["contributionCount"])})
        all_days.sort(key=lambda x: x["date"])
        valid_days = [d for d in all_days if d["date"] <= today_date.isoformat()]
        daily_contrib_30d = valid_days[-30:] if len(valid_days) >= 30 else valid_days
        contrib_last_year: int | None = int(contrib_cal.get("totalContributions", 0))
        contrib_available = True
        contrib_note = (
            f"{daily_contrib_30d[0]['date']} to {daily_contrib_30d[-1]['date']}"
            if daily_contrib_30d
            else "No days returned"
        )
    else:
        daily_contrib_30d = []
        contrib_last_year = None
        contrib_available = False
        contrib_note = "Unavailable without GitHub GraphQL token"

    cum_forks_30d, forks_available, forks_note = _build_cumulative_forks_30d(repos, today_date)

    # Sort all_own_public_repos consistently
    sorted_all = sorted(
        repos,
        key=lambda r: (
            int(r.get("stargazerCount", 0)),
            int(r.get("forkCount", 0)),
            r.get("updatedAt") or "",
        ),
        reverse=True,
    )

    snapshot: dict[str, Any] = {
        "username": username,
        "fetched_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_utc": today_date.isoformat(),
        "api_mode": raw_bundle["api_mode"],
        "auth_mode": "token" if auth_source != "unauthenticated" else "unauthenticated",
        "stats": {
            "total_stars": total_stars,
            "total_forks": total_forks,
            "followers": int(user_meta["followers"]),
            "contributions_last_year": contrib_last_year,
            "public_repos_total": int(user_meta["all_public_repos"]),
            "own_public_repos": int(user_meta["own_public_repos"]),
        },
        "featured_repos": featured_repos,
        "all_own_public_repos": [
            {
                "name": r["name"],
                "stars": int(r.get("stargazerCount", 0)),
                "forks": int(r.get("forkCount", 0)),
                "updated_at": r.get("updatedAt"),
                "language": (r.get("primaryLanguage") or {}).get("name") or "Unknown",
            }
            for r in sorted_all
        ],
        "charts": {
            "daily_contributions_30d": {
                "available": contrib_available,
                "period_label": contrib_note,
                "series": daily_contrib_30d,
            },
            "cumulative_forks_30d": {
                "available": forks_available,
                "period_label": forks_note,
                "series": cum_forks_30d,
            },
            "languages_by_bytes": languages_sorted,
            "stars_by_repo": star_repos,
        },
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with GITHUB_STATS_PATH.open("w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, indent=2)
    history = _update_history(snapshot)
    snapshot["history_snapshots_count"] = len(history)
    return snapshot


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Fetch real GitHub data for profile build.")
    parser.add_argument("--username", default="milindbathla")
    parser.add_argument("--cached", action="store_true", help="Reuse cached data/github_stats.json.")
    args = parser.parse_args()
    data = fetch_and_save_github_data(username=args.username, use_cache=args.cached)
    print(
        json.dumps(
            {
                "username": data["username"],
                "api_mode": data["api_mode"],
                "stats": data["stats"],
                "featured_repos": [
                    {
                        "name": r["name"],
                        "technologies": r["technologies"],
                        "substance_score": r["substance_score"],
                        "description": r["description"],
                    }
                    for r in data["featured_repos"]
                ],
                "history_snapshots_count": data["history_snapshots_count"],
            },
            indent=2,
        )
    )
