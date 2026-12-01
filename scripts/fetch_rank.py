#!/usr/bin/env python3
"""Fetch GitHub Trending, expand the candidate pool, and build ranked snapshots.

Only the Python standard library is required. The script is designed to run both
locally and in GitHub Actions. It never replaces good data with an empty result.
"""
from __future__ import annotations

import argparse
import html
import http.client
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE_TTL_SECONDS = 55 * 60
CN_TZ = timezone(timedelta(hours=8))
PERIODS = ("daily", "weekly", "monthly")
PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
PERIOD_LABEL = {"daily": "近 24 小时飙升榜", "weekly": "近 7 天飙升榜", "monthly": "本月飙升榜"}
PERIOD_STAR_LABEL = {"daily": "近 24 小时新增", "weekly": "近 7 天新增", "monthly": "本月新增"}
# Monthly is a calendar month, not a rolling 30-day window. Daily and weekly
# stay rolling windows. The baseline is the last snapshot before the 1st.
MONTHLY_ARCHIVE_MONTHS = 3
USER_AGENT = "StarPulse-rank-builder/1.0"

LANGUAGE_COLORS = {
    "Python": "#3572A5", "TypeScript": "#3178c6", "JavaScript": "#f1e05a",
    "Shell": "#89e051", "Rust": "#dea584", "Go": "#00ADD8", "C": "#555555",
    "C++": "#f34b7d", "C#": "#178600", "Java": "#b07219", "Kotlin": "#A97BFF",
    "Swift": "#F05138", "Dart": "#00B4AB", "Ruby": "#701516", "PHP": "#4F5D95",
    "HTML": "#e34c26", "CSS": "#563d7c", "Vue": "#41b883", "Svelte": "#ff3e00",
    "Lua": "#000080", "Lean": "#4d5dff", "Unknown": "#8c959f",
}

CATEGORY_RULES = [
    ("Skills/MCP工具", ("skill", "mcp", "plugin", "技能", "mcp server")),
    ("AI/智能体", ("agent", "ai", "llm", "gpt", "model", "人工智能", "智能体", "大模型")),
    ("安全/审计", ("security", "audit", "vulnerab", "red-team", "pentest", "漏洞", "审计")),
    ("多媒体/视频", ("video", "audio", "image", "media", "视频", "图像", "音频")),
    ("数据/数据库", ("database", "postgres", "redis", "data", "etl", "数据库", "数据")),
    ("部署/运维", ("devops", "docker", "kubernetes", "deploy", "运维", "部署")),
    ("前端/Web", ("frontend", "react", "vue", "web", "browser", "前端")),
    ("学术/研究", ("research", "paper", "arxiv", "math", "研究", "论文")),
    ("开发工具/CLI", ("cli", "terminal", "command", "sdk", "compiler", "tool", "开发工具")),
]


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def iso_now() -> str:
    return now_cn().isoformat(timespec="seconds")


def request_text(url: str, token: str | None = None, timeout: int = 25) -> str:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                chunks: list[bytes] = []
                while True:
                    try:
                        chunk = response.read(65536)
                    except http.client.IncompleteRead as exc:
                        chunks.append(exc.partial)
                        partial = b"".join(chunks).decode("utf-8", "replace")
                        if "</html>" in partial.lower():
                            return partial
                        raise
                    if not chunk:
                        return b"".join(chunks).decode("utf-8", "replace")
                    chunks.append(chunk)
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    raise last_error or RuntimeError(f"request failed: {url}")


def request_json(url: str, token: str | None = None, timeout: int = 25) -> dict[str, Any]:
    return json.loads(request_text(url, token=token, timeout=timeout))


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def has_cjk(value: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", value or ""))


def parse_int(value: str) -> int:
    match = re.search(r"[\d,]+", value or "")
    return int(match.group(0).replace(",", "")) if match else 0


def parse_trending(period: str, page: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    blocks = re.findall(r'<article class="Box-row">(.*?)</article>', page, flags=re.S)
    for index, block in enumerate(blocks, start=1):
        heading = re.search(r"<h2[^>]*>(.*?)</h2>", block, flags=re.S)
        if not heading:
            continue
        anchor = re.search(r'<a[^>]+href="/([^"/]+)/([^"/]+)"[^>]*>(.*?)</a>', heading.group(1), flags=re.S)
        if not anchor:
            continue
        owner, name = anchor.group(1), anchor.group(2)
        full_name = f"{owner}/{name}"
        description_match = re.search(r"<p[^>]*>(.*?)</p>", block, flags=re.S)
        description = clean_text(re.sub(r"<[^>]+>", " ", description_match.group(1))) if description_match else ""
        avatar_match = re.search(r'<img[^>]+src="(https://avatars\.githubusercontent\.com/[^"]+)"', block)
        owner_avatar = html.unescape(avatar_match.group(1)) if avatar_match else ""
        language_match = re.search(r'itemprop="programmingLanguage">(.*?)</span>', block, flags=re.S)
        language = clean_text(language_match.group(1)) if language_match else "Unknown"
        color_match = re.search(r'repo-language-color"[^>]*background-color:\s*([^;"\s]+)', block)
        language_color = color_match.group(1) if color_match else LANGUAGE_COLORS.get(language, "#8c959f")
        stars_match = re.search(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', block, flags=re.S)
        forks_match = re.search(r'href="/[^"]+/forks"[^>]*>(.*?)</a>', block, flags=re.S)
        stars = parse_int(clean_text(re.sub(r"<[^>]+>", " ", stars_match.group(1)))) if stars_match else 0
        forks = parse_int(clean_text(re.sub(r"<[^>]+>", " ", forks_match.group(1)))) if forks_match else 0
        period_match = re.search(r"([\d,]+)\s+stars?\s+(today|this week|this month)", block, flags=re.I)
        period_stars = parse_int(period_match.group(1)) if period_match else 0
        items.append({
            "rank": index,
            "fullName": full_name,
            "owner": owner,
            "name": name,
            "url": f"https://github.com/{full_name}",
            "description": description,
            "language": language,
            "languageColor": language_color,
            "stars": stars,
            "forks": forks,
            "periodStars": period_stars,
            "periodLabel": PERIOD_STAR_LABEL[period],
            "growthSource": "trending",
            "growthExact": bool(period_match),
            "createdAt": "",
            "pushedAt": "",
            "topics": [],
            "license": "",
            "ownerAvatar": owner_avatar,
            "ownerHomepage": "",
            "homepage": "",
            "watchers": stars,
            "openIssues": 0,
            "defaultBranch": "",
            "archived": False,
            "isFork": False,
            "ownerType": "",
            "contributors": [],
            "enriched": False,
            "tags": [],
            "source": "trending",
        })
    return items


def search_candidates(token: str | None, days: int = 100) -> list[dict[str, Any]]:
    candidates: dict[str, dict[str, Any]] = {}
    windows = (1, 3, 7, 14, 30, 90)
    for days_back in windows:
        since = (now_cn().date() - timedelta(days=days_back)).isoformat()
        query = f"created:>{since}"
        url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({
            "q": query, "sort": "stars", "order": "desc", "per_page": days,
        })
        try:
            payload = request_json(url, token=token, timeout=30)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"search window {days_back}d failed: {exc}", file=sys.stderr)
            time.sleep(2)
            continue
        for raw in payload.get("items", []):
            full_name = raw.get("full_name")
            if not full_name or full_name in candidates:
                continue
            owner, _, name = full_name.partition("/")
            license_raw = raw.get("license") or {}
            candidates[full_name] = {
                "rank": 0,
                "fullName": full_name,
                "owner": owner,
                "name": name,
                "url": raw.get("html_url", f"https://github.com/{full_name}"),
                "description": clean_text(raw.get("description") or ""),
                "language": raw.get("language") or "Unknown",
                "languageColor": LANGUAGE_COLORS.get(raw.get("language") or "Unknown", "#8c959f"),
                "stars": raw.get("stargazers_count", 0),
                "forks": raw.get("forks_count", 0),
                "periodStars": 0,
                "periodLabel": "",
                "growthSource": "snapshot",
                "growthExact": False,
                "createdAt": (raw.get("created_at") or "")[:10],
                "pushedAt": (raw.get("pushed_at") or "")[:10],
                "topics": raw.get("topics") or [],
                "license": license_raw.get("spdx_id") or "",
                "ownerAvatar": (raw.get("owner") or {}).get("avatar_url", ""),
                "ownerHomepage": (raw.get("owner") or {}).get("html_url", ""),
                "homepage": raw.get("homepage") or "",
                "watchers": raw.get("watchers_count", raw.get("stargazers_count", 0)),
                "openIssues": raw.get("open_issues_count", 0),
                "defaultBranch": raw.get("default_branch", ""),
                "archived": raw.get("archived", False),
                "isFork": raw.get("fork", False),
                "ownerType": (raw.get("owner") or {}).get("type", ""),
                "contributors": [],
                "enriched": True,
                "tags": [],
                "source": "search",
            }
        time.sleep(1.2)
    return list(candidates.values())


def enrich_trending(items: list[dict[str, Any]], token: str | None, limit: int = 30) -> None:
    for item in items[:limit]:
        try:
            raw = request_json(f"https://api.github.com/repos/{item['fullName']}", token=token, timeout=20)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"enrich {item['fullName']} failed: {exc}", file=sys.stderr)
            continue
        license_raw = raw.get("license") or {}
        item.update({
            "description": clean_text(raw.get("description") or item.get("description", "")),
            "language": raw.get("language") or item.get("language", "Unknown"),
            "languageColor": LANGUAGE_COLORS.get(raw.get("language") or "Unknown", item.get("languageColor", "#8c959f")),
            "stars": raw.get("stargazers_count", item.get("stars", 0)),
            "forks": raw.get("forks_count", item.get("forks", 0)),
            "createdAt": (raw.get("created_at") or "")[:10],
            "pushedAt": (raw.get("pushed_at") or "")[:10],
            "topics": raw.get("topics") or [],
            "license": license_raw.get("spdx_id") or "",
            "ownerAvatar": (raw.get("owner") or {}).get("avatar_url", ""),
            "ownerHomepage": (raw.get("owner") or {}).get("html_url", ""),
            "homepage": raw.get("homepage") or "",
            "watchers": raw.get("watchers_count", item.get("stars", 0)),
            "openIssues": raw.get("open_issues_count", 0),
            "defaultBranch": raw.get("default_branch", ""),
            "archived": raw.get("archived", False),
            "isFork": raw.get("fork", False),
            "ownerType": (raw.get("owner") or {}).get("type", ""),
            "enriched": True,
        })
        time.sleep(0.25)


def embedded_string(page: str, key: str) -> str:
    match = re.search(r'"' + re.escape(key) + r'"\s*:\s*("(?:\\.|[^"\\])*")', page)
    if not match:
        return ""
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return ""


def embedded_int(page: str, key: str) -> int | None:
    match = re.search(r'"' + re.escape(key) + r'"\s*:\s*(\d+)', page)
    return int(match.group(1)) if match else None


def refresh_repository_html(item: dict[str, Any]) -> dict[str, Any]:
    """Refresh public metrics from the repository page when the API is unavailable."""
    try:
        page = request_text(item["url"], timeout=25)
    except Exception as exc:
        item["htmlRefreshError"] = str(exc)
        return item
    stars = embedded_int(page, "stargazerCount")
    forks = embedded_int(page, "forksCount")
    watchers = embedded_int(page, "watcherCount")
    default_branch = embedded_string(page, "defaultBranch")
    created_at = embedded_string(page, "createdAt")
    owner_avatar = embedded_string(page, "ownerAvatar")
    description = embedded_string(page, "description")
    spdx = embedded_string(page, "spdxId")
    archived = embedded_string(page, "isArchived")
    is_fork = embedded_string(page, "isFork")
    if stars is not None:
        item["stars"] = stars
    if forks is not None:
        item["forks"] = forks
    if watchers is not None:
        item["watchers"] = watchers
    if default_branch:
        item["defaultBranch"] = default_branch
    if created_at:
        item["createdAt"] = created_at[:10]
    if owner_avatar:
        item["ownerAvatar"] = owner_avatar
    if description:
        item["description"] = clean_text(description)
    if spdx:
        item["license"] = spdx
    if archived:
        item["archived"] = archived == "true"
    if is_fork:
        item["isFork"] = is_fork == "true"
    item["enriched"] = True
    item["htmlRefreshedAt"] = iso_now()
    return item


def refresh_repositories_html(items: list[dict[str, Any]], limit: int = 400, workers: int = 8) -> None:
    targets = items[:limit]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(refresh_repository_html, item): item for item in targets}
        for completed, future in enumerate(as_completed(futures), start=1):
            item = futures[future]
            try:
                future.result()
            except Exception as exc:
                item["htmlRefreshError"] = str(exc)
            if completed % 25 == 0 or completed == len(targets):
                print(f"html refresh: {completed}/{len(targets)}", file=sys.stderr)


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def closest_snapshot(target: date, period: str | None = None) -> dict[str, int]:
    candidates: list[tuple[int, dict[str, int]]] = []
    for path in sorted((DATA / "snapshots").glob("*.json")):
        try:
            snapshot_date = date.fromisoformat(path.stem[:10])
        except ValueError:
            continue
        payload = load_json(path, {})
        stars = payload.get("stars", payload)
        if isinstance(stars, dict):
            candidates.append((abs((snapshot_date - target).days), {k: v for k, v in stars.items() if isinstance(v, int)}))

    if period:
        for path in sorted((DATA / "archive" / period).glob("*.json")):
            payload = load_json(path, {})
            try:
                snapshot_date = date.fromisoformat(payload.get("date", path.stem)[:10])
            except ValueError:
                continue
            stars = {item["fullName"]: item.get("stars", 0) for item in payload.get("items", []) if item.get("fullName")}
            candidates.append((abs((snapshot_date - target).days), stars))

    for path in sorted((DATA / "history").glob("*.json")):
        payload = load_json(path, {})
        try:
            snapshot_date = date.fromisoformat(payload.get("date", path.stem)[:10])
        except ValueError:
            continue
        periods = (period,) if period else PERIODS
        for name in periods:
            stars = {item["fullName"]: item.get("stars", 0) for item in payload.get("periods", {}).get(name, {}).get("items", []) if item.get("fullName")}
            candidates.append((abs((snapshot_date - target).days), stars))

    if not candidates:
        return {}
    nearest = min(distance for distance, _ in candidates)
    if period == "monthly" and nearest > 2:
        archived = sorted((DATA / "archive" / "monthly").glob("*.json"))
        if archived:
            payload = load_json(archived[-1], {})
            return {item["fullName"]: item.get("stars", 0) for item in payload.get("items", []) if item.get("fullName")}
    if nearest > 2:
        return {}
    for distance, stars in candidates:
        if distance == nearest and stars:
            return stars
    return {}


def categories(item: dict[str, Any]) -> list[str]:
    text = " ".join([
        item.get("fullName", ""), item.get("description", ""),
        " ".join(item.get("topics", [])), " ".join(item.get("tags", [])),
    ]).lower()
    found = [name for name, words in CATEGORY_RULES if any(word in text for word in words)]
    return (found or ["其他"])[:3]


FUNCTION_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Agent Skills", ("agent skill", "skills", "skillkit", "claude skill")),
    ("MCP Server", ("mcp server", "model context protocol", "mcp-", "-mcp", "mcp")),
    ("浏览器自动化", ("browser", "playwright", "puppeteer", "selenium")),
    ("代码代理", ("coding agent", "code agent", "cli-anything", "opencode")),
    ("工作流编排", ("workflow", "orchestrat", "automation")),
    ("知识检索", ("knowledge", "rag", "retrieval", "search")),
    ("安全审计", ("security", "audit", "bug bounty", "pentest")),
    ("数据连接", ("database", "postgres", "supabase", "data connector")),
    ("文档处理", ("document", "docs", "pdf", "notion")),
    ("云端服务", ("cloud", "deploy", "serverless", "docker")),
]


def function_tags(item: dict[str, Any]) -> list[str]:
    if "Skills/MCP工具" not in item.get("categories", []):
        return []
    text = " ".join([
        item.get("fullName", ""), item.get("description", ""),
        " ".join(item.get("topics", [])),
    ]).lower()
    return [name for name, words in FUNCTION_RULES if any(word in text for word in words)][:3]


def statuses(item: dict[str, Any], period_stars: int) -> list[str]:
    result: list[str] = []
    try:
        age = (now_cn().date() - date.fromisoformat(item.get("createdAt", "")[:10])).days
    except Exception:
        age = 9999
    if age < 90 and period_stars >= 500:
        result.append("新项目爆发")
    if item.get("presentPrevious"):
        result.append("持续上升")
    try:
        recent_commit = (now_cn().date() - date.fromisoformat(item.get("pushedAt", "")[:10])).days <= 30
    except Exception:
        recent_commit = False
    if item.get("license") and recent_commit:
        result.append("生产可用")
    text = (item.get("description", "") + " " + " ".join(item.get("topics", []))).lower()
    if "good-first-issue" in text or "good first issue" in text:
        result.append("新手友好")
    return result or ["观察"]


def load_translations() -> dict[str, str]:
    return load_json(DATA / "translations.json", {})


def previous_ranks(period: str) -> dict[str, int]:
    history_dir = DATA / "history"
    files = sorted(history_dir.glob("*.json"))
    if len(files) < 2:
        return {}
    payload = load_json(files[-2], {})
    period_data = payload.get("periods", {}).get(period, {})
    return {item["fullName"]: item["rank"] for item in period_data.get("items", []) if item.get("fullName")}


def period_window(period: str, today: date | None = None) -> tuple[str, date]:
    """Return (window_start_iso, baseline_target_date) for a period."""
    current = today or now_cn().date()
    if period == "monthly":
        first = current.replace(day=1)
        return first.isoformat(), first - timedelta(days=1)
    start = current - timedelta(days=PERIOD_DAYS[period])
    return start.isoformat(), start


def build_period(period: str, pool: dict[str, dict[str, Any]], trending: list[dict[str, Any]], translations: dict[str, str]) -> dict[str, Any]:
    window_start, baseline_target = period_window(period)
    baseline = closest_snapshot(baseline_target, period=period)
    previous = previous_ranks(period)
    # GitHub Trending's own "stars this period" is a rolling 30-day figure for
    # the monthly page. A calendar-month board must ignore it and use the
    # month-start snapshot baseline instead.
    trust_trending_growth = period != "monthly"
    merged: dict[str, dict[str, Any]] = {}
    for item in trending:
        merged[item["fullName"]] = dict(item)
    for full_name, item in pool.items():
        if full_name not in merged:
            merged[full_name] = dict(item)
            merged[full_name]["growthSource"] = "snapshot"
            merged[full_name]["periodStars"] = 0
            merged[full_name]["growthExact"] = False

    for full_name, item in merged.items():
        base_stars = baseline.get(full_name)
        if trust_trending_growth and item.get("growthSource") == "trending" and item.get("periodStars", 0) > 0:
            pass
        elif base_stars is not None:
            item["periodStars"] = max(item["stars"] - base_stars, 0)
            item["growthSource"] = "snapshot"
            item["growthExact"] = True
        elif item.get("createdAt", "") >= window_start:
            # A repository created inside the selected window has accumulated
            # all of its current stars inside that window.
            item["periodStars"] = item.get("stars", 0)
            item["growthSource"] = "created-window"
            item["growthExact"] = True
        else:
            item["periodStars"] = 0
            item["growthSource"] = "unavailable"
            item["growthExact"] = False
        item["periodLabel"] = PERIOD_STAR_LABEL[period]
        old_rank = previous.get(full_name)
        item["rankDelta"] = (old_rank - item["rank"]) if old_rank and item.get("rank") else None
        item["presentPrevious"] = bool(old_rank)

    ordered = sorted(merged.values(), key=lambda x: (x.get("periodStars", 0), x.get("stars", 0)), reverse=True)[:100]
    for rank, item in enumerate(ordered, start=1):
        item["rank"] = rank
        if item["fullName"] in previous:
            item["rankDelta"] = previous[item["fullName"]] - rank
        item["categories"] = categories(item)
        item["category"] = item["categories"][0]
        item["functionTags"] = function_tags(item)
        item["statuses"] = statuses(item, item.get("periodStars", 0))
        description = item.get("description", "")
        translated = translations.get(item["fullName"], "")
        item["summaryZh"] = translated or description or "暂无介绍"
        # A description already written in Chinese needs no "untranslated" flag.
        item["summaryIsTranslation"] = bool(translated) or has_cjk(description)
        item["growthPercent"] = round(item.get("periodStars", 0) / max(item.get("stars", 1), 1) * 100, 1)
    return {
        "period": period,
        "periodLabel": PERIOD_LABEL[period],
        "updatedAt": iso_now(),
        "source": "GitHub Trending + GitHub Search API + snapshot diff",
        "count": len(ordered),
        "tagCounts": tag_counts(ordered),
        "items": ordered,
    }


def tag_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        for tag in item.get("categories", []):
            counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def _enrich_archive_item(item: dict[str, Any], translations: dict[str, str] | None = None) -> dict[str, Any]:
    if not item.get("categories"):
        item["categories"] = categories(item)
        item["category"] = item["categories"][0]
    if not item.get("functionTags"):
        item["functionTags"] = function_tags(item)
    if item.get("statuses") is None:
        item["statuses"] = statuses(item, item.get("periodStars", 0))
    translated = (translations or {}).get(item.get("fullName", ""), "")
    if translated:
        item["summaryZh"] = translated
        item["summaryIsTranslation"] = translated != (item.get("description") or "")
    elif not item.get("summaryZh"):
        item["summaryZh"] = item.get("description") or "暂无介绍"
    return item


def monthly_archive() -> dict[str, dict[str, Any]]:
    """Build per-calendar-month boards, newest first.

    Priority: current data/monthly.json (natural month) > archived natural
    months > history snapshots (rolling 30 days, flagged in archiveNote).
    """
    result: dict[str, dict[str, Any]] = {}
    today = now_cn().date()
    current_key = today.strftime("%Y-%m")

    def stamp(payload: dict[str, Any], key: str, note: str, window: str) -> dict[str, Any]:
        out = dict(payload)
        label = f"{int(key.split('-')[1])}月飙升榜"
        out["label"] = label
        out["periodLabel"] = label
        out["window"] = window
        out["archiveMonth"] = key
        out["archiveNote"] = note
        return out

    for path in sorted((DATA / "history").glob("*.json")):
        board = load_json(path, {}).get("periods", {}).get("monthly", {})
        if not board.get("items"):
            continue
        key = path.stem[:7]
        if key >= current_key:
            continue
        result[key] = stamp(
            board, key,
            f"该月采用 {path.stem} 的滚动 30 天快照存档，不是严格自然月榜单",
            f"滚动 30 天 · {path.stem} 快照",
        )

    for path in sorted((DATA / "archive" / "monthly").glob("*.json")):
        payload = load_json(path, {})
        if not payload.get("items"):
            continue
        key = path.stem[:7]
        if key >= current_key:
            continue
        start = (payload.get("rangeStart") or "")[:10]
        end = (payload.get("rangeEnd") or "")[:10]
        window = f"{start} 至 {end}" if start and end else f"{key} 自然月"
        result[key] = stamp(payload, key, "自然月归档，按当月 1 日至月末新增统计", window)

    current = load_json(DATA / "monthly.json", {})
    if current.get("items"):
        result[current_key] = stamp(
            current, current_key,
            "当月自然月榜，按本月 1 日起累计新增统计",
            f"{current_key}-01 至 {today.isoformat()}",
        )

    translations = load_translations()
    ordered = dict(sorted(result.items(), reverse=True)[:MONTHLY_ARCHIVE_MONTHS])
    for key, board in ordered.items():
        label = f"{int(key.split('-')[1])}月新增"
        items = [_enrich_archive_item(dict(item), translations) for item in board.get("items", [])[:100]]
        for item in items:
            item["periodLabel"] = label
        board["items"] = items
        board["count"] = len(items)
    return ordered


def cache_is_fresh(force: bool) -> bool:
    if force:
        return False
    meta = load_json(DATA / "meta.json", {})
    try:
        updated = datetime.fromisoformat(meta.get("updatedAt", ""))
        return (now_cn() - updated).total_seconds() < CACHE_TTL_SECONDS
    except (ValueError, TypeError):
        return False


def load_existing_pool() -> dict[str, dict[str, Any]]:
    pool: dict[str, dict[str, Any]] = {}
    for period in PERIODS:
        payload = load_json(DATA / f"{period}.json", {})
        for item in payload.get("items", []):
            if item.get("fullName"):
                pool.setdefault(item["fullName"], dict(item))
    return pool


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    global DATA
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="ignore the 55-minute cache")
    parser.add_argument("--skip-search", action="store_true", help="only refresh GitHub Trending")
    parser.add_argument("--no-enrich", action="store_true", help="do not call repository metadata API")
    parser.add_argument("--refresh-html", action="store_true", help="refresh public repository metrics from GitHub HTML")
    parser.add_argument("--data-dir", type=Path, default=DATA, help="override the data directory (useful for tests)")
    args = parser.parse_args()
    DATA = args.data_dir.resolve()

    if cache_is_fresh(args.force):
        print("cache is fresh; skip")
        return 0

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    trending_by_period: dict[str, list[dict[str, Any]]] = {}
    for period in PERIODS:
        try:
            page = request_text(f"https://github.com/trending?since={period}")
            items = parse_trending(period, page)
            if not items:
                raise ValueError("parsed zero repositories")
            trending_by_period[period] = items
            print(f"{period}: {len(items)} trending repositories")
        except Exception as exc:
            print(f"{period}: trending failed: {exc}", file=sys.stderr)

    if not trending_by_period:
        print("all trending requests failed; keeping existing data", file=sys.stderr)
        return 1

    unique_trending = {item["fullName"]: item for items in trending_by_period.values() for item in items}
    existing_pool = load_existing_pool()
    for item in unique_trending.values():
        cached = existing_pool.get(item["fullName"], {})
        for key, value in cached.items():
            if not item.get(key) and value not in (None, "", [], {}):
                item[key] = value
    if not args.no_enrich:
        enrich_trending(list(unique_trending.values()), token=token)

    search_items = [] if args.skip_search else search_candidates(token=token)
    pool = dict(existing_pool)
    pool.update({item["fullName"]: item for item in search_items})
    for item in unique_trending.values():
        pool[item["fullName"]] = item
    if args.refresh_html:
        refresh_repositories_html(list(pool.values()))

    translations = load_translations()
    results: dict[str, dict[str, Any]] = {}
    for period in PERIODS:
        if period in trending_by_period:
            results[period] = build_period(period, pool, trending_by_period[period], translations)
            continue
        existing = load_json(DATA / f"{period}.json", {})
        if existing.get("count"):
            results[period] = existing
            print(f"{period}: keeping previous data", file=sys.stderr)
        else:
            results[period] = {
                "period": period,
                "periodLabel": PERIOD_LABEL[period],
                "updatedAt": iso_now(),
                "source": "unavailable",
                "count": 0,
                "tagCounts": {},
                "items": [],
            }
            print(f"{period}: no data available", file=sys.stderr)
    for period, payload in results.items():
        if payload["count"]:
            write_json(DATA / f"{period}.json", payload)

    today = now_cn().date().isoformat()
    snapshot_path = DATA / "snapshots" / f"{today}.json"
    old_snapshot = load_json(snapshot_path, {})
    stars = old_snapshot.get("stars", {}) if isinstance(old_snapshot, dict) else {}
    stars.update({name: item.get("stars", 0) for name, item in pool.items()})
    write_json(snapshot_path, {"updatedAt": iso_now(), "stars": stars})
    write_json(DATA / "snapshots" / "latest.json", {"updatedAt": iso_now(), "stars": stars})

    history_path = DATA / "history" / f"{today}.json"
    if not history_path.exists():
        write_json(history_path, {"date": today, "updatedAt": iso_now(), "periods": results})
    else:
        history = load_json(history_path, {"date": today, "periods": {}})
        history["updatedAt"] = iso_now()
        history["periods"] = results
        write_json(history_path, history)

    meta = {
        "updatedAt": iso_now(),
        "counts": {period: results[period]["count"] for period in PERIODS},
        "generator": "scripts/fetch_rank.py",
        "source": "https://github.com/trending",
        "periods": list(PERIODS),
        "freshPeriods": [period for period in PERIODS if results[period]["count"]],
        "tagCounts": {period: results[period]["tagCounts"] for period in PERIODS},
    }
    write_json(DATA / "meta.json", meta)
    print(json.dumps(meta["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
