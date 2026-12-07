"""Fetch real GitHub profile statistics, repositories, languages, and historical snapshots.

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
from pathlib import Path
from typing import Any

import requests

from config import DATA_DIR, GITHUB_STATS_PATH, HISTORY_PATH

GRAPHQL_URL = "https://api.github.com/graphql"
REST_BASE = "https://api.github.com"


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
    # Strip markdown links [label](url) -> label
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Strip inline HTML tags and markdown emphasis/code
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_~]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _truncate_one_line(text: str, max_len: int = 92) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-") + "..."


def _extract_readme_summary(md_text: str, repo_name: str) -> str | None:
    """Extract a concise factual one-line summary from a repository README."""
    lines = md_text.splitlines()
    in_code = False
    current_section = ""
    candidates: list[tuple[int, str]] = []  # (priority, text)

    preferred_sections = ("overview", "solution", "about", "summary", "description", "executive summary")
    para_buf: list[str] = []

    def flush_para(is_quote: bool = False) -> None:
        if not para_buf:
            return
        raw = " ".join(para_buf)
        para_buf.clear()
        cleaned = _clean_markdown_line(raw)
        if len(cleaned) < 20:
            return
        # Skip pure badge/TOC/attribution fluff
        low = cleaned.lower()
        if low.startswith("table of contents") or low.startswith("built for ") or low.startswith("phase "):
            return
        # Take first complete sentence if clear
        first_sent = re.split(r"(?<=[.!?])\s+", cleaned, maxsplit=1)[0]
        sentence = first_sent if len(first_sent) >= 24 else cleaned
        prio = 3
        if repo_name.lower() in sentence.lower():
            prio = 0
        elif any(sec in current_section for sec in preferred_sections):
            prio = 1
        elif is_quote:
            prio = 2
        candidates.append((prio, sentence))

    for line in lines:
        s = line.strip()
        if s.startswith("```"):
            flush_para()
            in_code = not in_code
            continue
        if in_code:
            continue
        if not s or s.startswith("---") or s.startswith("==="):
            flush_para()
            continue
        if s.startswith("#"):
            flush_para()
            current_section = _clean_markdown_line(s.lstrip("#")).lower()
            continue
        # Skip badge lines, HTML blocks, list items / TOC links, tables
        if (
            s.startswith("[![")
            or s.startswith("![")
            or s.startswith("<")
            or s.startswith("- ")
            or s.startswith("* ")
            or re.match(r"^\d+\.\s", s)
            or s.startswith("|")
        ):
            flush_para()
            continue
        if s.startswith(">"):
            flush_para()
            qtxt = _clean_markdown_line(s.lstrip("> "))
            if len(qtxt) >= 25 and not qtxt.lower().startswith("built for"):
                # Avoid tiny mottos like "Forge. Test. Refine."
                if len(qtxt.split()) >= 5:
                    candidates.append((2, qtxt))
            continue
        para_buf.append(s)

    flush_para()
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return _truncate_one_line(candidates[0][1], max_len=92)


def _inspect_repo_description(
    username: str,
    repo_name: str,
    headers: dict[str, str],
) -> tuple[str, str]:
    """Inspect README or top-level files for a factual description. Returns (description, source)."""
    # Try README first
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
                summary = _extract_readme_summary(md_text, repo_name)
                if summary:
                    return summary, "readme"
    except requests.RequestException:
        pass

    # Fallback: inspect top-level files
    try:
        resp = requests.get(
            f"{REST_BASE}/repos/{username}/{repo_name}/contents",
            headers=headers,
            timeout=15,
        )
        if resp.status_code == 200 and isinstance(resp.json(), list):
            names = [item.get("name", "") for item in resp.json() if item.get("name")]
            meaningful = [n for n in names if not n.startswith(".")][:4]
            if meaningful:
                return _truncate_one_line(f"Includes {', '.join(meaningful)}."), "contents"
    except requests.RequestException:
        pass

    return "No description provided.", "none"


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
            "contributions": None,  # Not available cleanly over public REST for 365 days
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

    # If there are forks in repo metadata but we couldn't retrieve timestamps, mark unavailable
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
    """Fetch GitHub data, resolve missing repo descriptions, update snapshots, and save JSON."""
    if use_cache and GITHUB_STATS_PATH.is_file():
        with GITHUB_STATS_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    token, auth_source = _get_token()
    headers = _headers(token)

    raw_bundle: dict[str, Any]
    if token:
        try:
            raw_bundle = _fetch_via_graphql(username, token)
        except Exception:
            raw_bundle = _fetch_via_rest(username, headers)
    else:
        raw_bundle = _fetch_via_rest(username, headers)

    user_meta = raw_bundle["user_meta"]
    repos = raw_bundle["repos"]

    # Sort own public non-fork repos: stars desc, forks desc, updatedAt desc
    def sort_key(r: dict[str, Any]) -> tuple[int, int, float]:
        ts = 0.0
        if r.get("updatedAt"):
            ts = datetime.fromisoformat(r["updatedAt"].replace("Z", "+00:00")).timestamp()
        return (int(r.get("stargazerCount", 0)), int(r.get("forkCount", 0)), ts)

    sorted_repos = sorted(repos, key=sort_key, reverse=True)

    # Build top 4 featured repositories, inspecting README/files if description is missing
    featured_repos: list[dict[str, Any]] = []
    for r in sorted_repos[:4]:
        raw_desc = (r.get("description") or "").strip()
        if raw_desc:
            desc = _truncate_one_line(raw_desc, max_len=92)
            desc_source = "github_description"
        else:
            desc, desc_source = _inspect_repo_description(username, r["name"], headers)

        lang_name = (r.get("primaryLanguage") or {}).get("name") or "Unknown"
        updated_iso = r.get("updatedAt") or ""
        updated_short = updated_iso[:10] if len(updated_iso) >= 10 else "Unknown"

        featured_repos.append({
            "name": r["name"],
            "url": r["url"],
            "description": desc,
            "description_source": desc_source,
            "language": lang_name,
            "stars": int(r.get("stargazerCount", 0)),
            "forks": int(r.get("forkCount", 0)),
            "updated_at": updated_iso,
            "updated_date": updated_short,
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

    # Stars distribution across own public non-fork repos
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

    # Daily contributions (last 30 days)
    contrib_cal = user_meta.get("contributions")
    if contrib_cal and contrib_cal.get("weeks"):
        all_days: list[dict[str, Any]] = []
        for wk in contrib_cal["weeks"]:
            for d in wk.get("contributionDays", []):
                all_days.append({"date": d["date"], "count": int(d["contributionCount"])})
        all_days.sort(key=lambda x: x["date"])
        # Filter up to today and take last 30 days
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
            "scope_note": "Stars, forks & languages cover own public non-fork repos; Public Repos shows total public (own non-fork count in sublabel).",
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
            for r in sorted_repos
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
                    {"name": r["name"], "language": r["language"], "forks": r["forks"], "description": r["description"]}
                    for r in data["featured_repos"]
                ],
                "top_languages": data["charts"]["languages_by_bytes"][:5],
                "history_snapshots_count": data["history_snapshots_count"],
            },
            indent=2,
        )
    )
