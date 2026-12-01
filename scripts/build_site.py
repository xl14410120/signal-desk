#!/usr/bin/env python3
"""Build the standalone Signal Desk site from ranked JSON and local assets."""
from __future__ import annotations

import base64
import html
import json
import mimetypes
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TEMPLATE = ROOT / "design-demos" / "dir-1.html"
OUTPUT = ROOT / "index.html"
AVATAR_DIR = ROOT / "assets" / "avatars"
COMMIT_CACHE = DATA / "commit-cache.json"
CN_TZ = timezone(timedelta(hours=8))
PERIODS = ("daily", "weekly", "monthly")
PERIOD_META = {
    "daily": {"label": "日榜", "window": "近 24 小时"},
    "weekly": {"label": "周榜", "window": "近 7 天"},
    "monthly": {"label": "月榜", "window": "本月"},
}
USER_AGENT = "StarPulse-site-builder/1.0"

sys.path.insert(0, str(ROOT / "scripts"))
import fetch_rank  # noqa: E402


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def request_text(url: str, timeout: int = 20) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def avatar_path(item: dict[str, Any]) -> Path | None:
    owner = re.sub(r"[^A-Za-z0-9_.-]", "_", item.get("owner", "unknown"))
    target = AVATAR_DIR / f"{owner}.png"
    if target.exists():
        return target
    url = item.get("ownerAvatar", "")
    if not url:
        return None
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=15) as response:
            AVATAR_DIR.mkdir(parents=True, exist_ok=True)
            target.write_bytes(response.read())
        return target
    except Exception:
        return None


def prefetch_avatars(items: list[dict[str, Any]], workers: int = 8) -> None:
    unique = {item.get("owner", "unknown"): item for item in items if item.get("owner")}
    targets = [item for item in unique.values() if not (AVATAR_DIR / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', item.get('owner', 'unknown'))}.png").exists()]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(avatar_path, item) for item in targets]
        for completed, future in enumerate(as_completed(futures), start=1):
            try:
                future.result()
            except Exception:
                pass
            if completed % 25 == 0 or completed == len(futures):
                print(f"avatar refresh: {completed}/{len(futures)}", file=sys.stderr)


def parse_commit_feed(feed: str) -> dict[str, str]:
    entry = re.search(r"<entry>(.*?)</entry>", feed, flags=re.S)
    if not entry:
        return {}
    block = entry.group(1)
    updated = re.search(r"<updated>([^<]+)</updated>", block)
    title = re.search(r"<title>(.*?)</title>", block, flags=re.S)
    message = html.unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else ""
    return {
        "latestCommitAt": updated.group(1) if updated else "",
        "latestCommitMessage": message,
    }


def refresh_commit(item: dict[str, Any], cache: dict[str, Any]) -> dict[str, Any]:
    name = item.get("fullName", "")
    cached = cache.get(name, {})
    fetched = cached.get("fetchedAt", "")
    try:
        fresh = (now_cn() - datetime.fromisoformat(fetched)).total_seconds() < 12 * 3600
    except (ValueError, TypeError):
        fresh = False
    if fresh and cached.get("latestCommitAt"):
        item.update({key: cached[key] for key in ("latestCommitAt", "latestCommitMessage") if key in cached})
        return item
    try:
        feed = request_text(f"https://github.com/{name}/commits.atom", timeout=20)
        commit = parse_commit_feed(feed)
        if commit.get("latestCommitAt"):
            commit["fetchedAt"] = now_cn().isoformat(timespec="seconds")
            cache[name] = commit
            item.update(commit)
    except Exception:
        pass
    return item


def prefetch_commits(items: list[dict[str, Any]], cache: dict[str, Any], workers: int = 8) -> None:
    unique = {item.get("fullName"): item for item in items if item.get("fullName")}
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(refresh_commit, item, cache) for item in unique.values()]
        for completed, future in enumerate(as_completed(futures), start=1):
            try:
                future.result()
            except Exception:
                pass
            if completed % 25 == 0 or completed == len(futures):
                print(f"commit refresh: {completed}/{len(futures)}", file=sys.stderr)


def normalize_item(source: dict[str, Any], translations: dict[str, str], mark_uri: str, live: bool, commit_cache: dict[str, Any]) -> dict[str, Any]:
    item = dict(source)
    name = item.get("fullName", "")
    item["categories"] = item.get("categories") or fetch_rank.categories(item)
    item["category"] = item.get("category") or item["categories"][0]
    item["functionTags"] = item.get("functionTags") or fetch_rank.function_tags(item)
    item["statuses"] = item.get("statuses") or fetch_rank.statuses(item, item.get("periodStars", 0))
    description = item.get("description", "")
    translated = translations.get(name, "")
    if translated:
        item["summaryZh"] = translated
        item["summaryIsTranslation"] = translated != description
    else:
        item["summaryZh"] = item.get("summaryZh") or description or "暂无介绍"
        item["summaryIsTranslation"] = bool(item.get("summaryIsTranslation"))
    item["growthPercent"] = (
        None
        if item.get("growthSource") == "unavailable"
        else round(
            item.get("periodStars", 0) / max(item.get("stars", 1), 1) * 100,
            1,
        )
    )
    path = avatar_path(item)
    item["avatar"] = data_uri(path) if path else mark_uri
    if live and name:
        refresh_commit(item, commit_cache)
    return item


def normalize_period(period: str, source: dict[str, Any], translations: dict[str, str], mark_uri: str, live: bool, commit_cache: dict[str, Any]) -> dict[str, Any]:
    items = [normalize_item(item, translations, mark_uri, live, commit_cache) for item in source.get("items", [])[:100]]
    counts: dict[str, int] = {}
    for item in items:
        for category in item["categories"]:
            counts[category] = counts.get(category, 0) + 1
    return {
        "label": source.get("label") or PERIOD_META[period]["label"],
        "window": source.get("window") or PERIOD_META[period]["window"],
        "updatedAt": source.get("updatedAt", ""),
        "source": source.get("source", "GitHub Trending + snapshot diff"),
        "count": len(items),
        "tagCounts": counts,
        "items": items,
    }


def main() -> int:
    mark_uri = data_uri(ROOT / "assets" / "github-mark.png")
    translations = load_json(DATA / "translations.json", {})
    commit_cache = load_json(COMMIT_CACHE, {})
    raw_periods = {period: load_json(DATA / f"{period}.json", {}) for period in PERIODS}
    live_items = [item for period in PERIODS for item in raw_periods[period].get("items", [])[:100]]
    prefetch_avatars(live_items)
    prefetch_commits(live_items, commit_cache)
    periods = {
        period: normalize_period(period, raw_periods[period], translations, mark_uri, True, commit_cache)
        for period in PERIODS
    }

    today = now_cn().date()
    history: dict[str, Any] = {}
    for offset in (1, 2):
        day = (today - timedelta(days=offset)).isoformat()
        bundle = load_json(DATA / "history" / f"{day}.json", {})
        normalized: dict[str, Any] = {}
        for period in PERIODS:
            # Weekly is a rolling window read live; only daily keeps a replayable archive.
            if period != "daily":
                continue
            source = bundle.get("periods", {}).get(period, {})
            # Only use a historical period when its own timestamp belongs to that date.
            if source.get("updatedAt", "")[:10] == day and source.get("items"):
                normalized[period] = normalize_period(period, source, translations, mark_uri, False, commit_cache)
        if normalized:
            history[day] = {"date": day, "updatedAt": bundle.get("updatedAt", ""), "periods": normalized}

    # Monthly is a calendar month with its own per-month archive.
    monthly_archive: dict[str, Any] = {}
    for key, board in fetch_rank.monthly_archive().items():
        monthly_archive[key] = normalize_period("monthly", board, translations, mark_uri, False, commit_cache)
        monthly_archive[key]["archiveNote"] = board.get("archiveNote", "")
        monthly_archive[key]["archiveMonth"] = key

    write_json(COMMIT_CACHE, commit_cache)
    snapshot = {
        "generatedAt": now_cn().isoformat(timespec="seconds"),
        "periods": periods,
        "history": history,
        "monthlyArchive": monthly_archive,
    }
    write_json(DATA / "site-snapshot.json", snapshot)

    template = TEMPLATE.read_text()
    payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    template, replacements = re.subn(
        r'<script type="application/json" id="snapshot-data">.*?</script>',
        lambda _match: f'<script type="application/json" id="snapshot-data">{payload}</script>',
        template,
        count=1,
        flags=re.S,
    )
    if replacements != 1:
        raise RuntimeError("snapshot placeholder not found")
    template = template.replace("../assets/github-mark.png", mark_uri)
    template = template.replace(
        "<title>Signal Desk / 信号台 — GitHub 项目热榜</title>",
        "<title>Signal Desk / 信号台 — GitHub 热榜过滤器</title>\n  <meta name=\"description\" content=\"按日、周、月查看 GitHub 项目的新增 Star、分类、Skills/MCP 专项与历史排名。\">",
    )
    OUTPUT.write_text(template)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")
    print("counts", {period: periods[period]["count"] for period in PERIODS})
    print("history", {day: list(bundle["periods"]) for day, bundle in history.items()})
    print("monthlyArchive", {key: bundle["count"] for key, bundle in monthly_archive.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
