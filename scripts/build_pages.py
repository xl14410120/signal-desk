#!/usr/bin/env python3
"""Build a lightweight GitHub Pages site from ranked JSON.

Unlike build_site.py, this keeps index.html small by loading data from an
external data.json instead of embedding 31 MB of snapshots and avatars.
Avatars stay as GitHub URLs, so no local asset bundling is needed.
"""
from __future__ import annotations

import json
import re
import sys
import base64
import mimetypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TEMPLATE = ROOT / "design-demos" / "dir-1.html"
OUT_DIR = ROOT / "dist-pages"
PERIODS = ("daily", "weekly", "monthly")
PERIOD_META = {
    "daily": {"label": "日榜", "window": "近 24 小时"},
    "weekly": {"label": "周榜", "window": "近 7 天"},
    "monthly": {"label": "月榜", "window": "本月"},
}
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_rank  # noqa: E402


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def normalize_item(item: dict, period: str) -> dict:
    categories = item.get("categories") or ["其他"]
    return {
        "rank": item.get("rank", 0),
        "fullName": item.get("fullName", ""),
        "owner": item.get("owner", ""),
        "name": item.get("name", ""),
        "url": item.get("url", ""),
        "description": item.get("description", ""),
        "language": item.get("language", "Unknown"),
        "languageColor": item.get("languageColor", "#9aa3af"),
        "stars": item.get("stars", 0),
        "forks": item.get("forks", 0),
        "periodStars": item.get("periodStars", 0),
        "periodLabel": item.get("periodLabel") or PERIOD_META[period]["window"] + "新增",
        "growthSource": item.get("growthSource", "unavailable"),
        "growthExact": bool(item.get("growthExact")),
        "createdAt": item.get("createdAt", ""),
        "pushedAt": item.get("pushedAt", ""),
        "topics": item.get("topics", []),
        "license": item.get("license", ""),
        "avatar": item.get("ownerAvatar", ""),
        "ownerAvatar": item.get("ownerAvatar", ""),
        "ownerHomepage": item.get("ownerHomepage", ""),
        "homepage": item.get("homepage", ""),
        "watchers": item.get("watchers", item.get("stars", 0)),
        "openIssues": item.get("openIssues", 0),
        "sizeKb": item.get("sizeKb", 0),
        "defaultBranch": item.get("defaultBranch", ""),
        "archived": bool(item.get("archived")),
        "isFork": bool(item.get("isFork")),
        "ownerType": item.get("ownerType", ""),
        "contributors": item.get("contributors", []),
        "enriched": bool(item.get("enriched")),
        "tags": item.get("tags", []),
        "source": "github-trending",
        "updatedAt": item.get("updatedAt", ""),
        "summaryZh": item.get("summaryZh", ""),
        "summaryIsTranslation": bool(item.get("summaryIsTranslation")),
        "categories": categories,
        "category": categories[0],
        "functionTags": item.get("functionTags", []),
        "statuses": item.get("statuses", []),
        "presentPrevious": item.get("presentPrevious", False),
        "rankDelta": item.get("rankDelta"),
    }


def normalize_period(period: str, source: dict | None = None) -> dict:
    raw = source if source is not None else load_json(DATA / f"{period}.json", {})
    items = raw.get("items", [])[:100]
    return {
        "label": raw.get("label") or PERIOD_META[period]["label"],
        "window": raw.get("window") or PERIOD_META[period]["window"],
        "updatedAt": raw.get("updatedAt", ""),
        "source": raw.get("source", "GitHub Trending 快照"),
        "count": len(items),
        "tagCounts": raw.get("tagCounts", {}),
        "items": [normalize_item(item, period) for item in items],
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    meta = load_json(DATA / "meta.json", {})
    monthly_archive: dict[str, Any] = {}
    for key, board in fetch_rank.monthly_archive().items():
        monthly_archive[key] = normalize_period("monthly", board)
        monthly_archive[key]["archiveNote"] = board.get("archiveNote", "")
        monthly_archive[key]["archiveMonth"] = key
    snapshot = {
        "generatedAt": meta.get("updatedAt", ""),
        "periods": {period: normalize_period(period) for period in PERIODS},
        "history": {},
        "monthlyArchive": monthly_archive,
    }

    html = TEMPLATE.read_text()
    # Replace the embedded snapshot script with an empty placeholder; a small
    # loader will fetch data.json at runtime.
    compact = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = re.sub(
        r'<script type="application/json" id="snapshot-data">.*?</script>',
        lambda _m: f'<script type="application/json" id="snapshot-data">{compact}</script>',
        html,
        flags=re.S,
    )
    # Embed the GitHub mark as a data URI so the Pages site has no local asset dependency.
    mark = ROOT / "assets" / "github-mark.png"
    if mark.exists():
        mime = mimetypes.guess_type(mark.name)[0] or "image/png"
        uri = "data:" + mime + ";base64," + base64.b64encode(mark.read_bytes()).decode("ascii")
        html = html.replace("../assets/github-mark.png", uri)

    (OUT_DIR / "index.html").write_text(html)
    (OUT_DIR / "data.json").write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))
    print(f"built {OUT_DIR / 'index.html'} ({len(html)} bytes)")
    print(f"built {OUT_DIR / 'data.json'} ({(OUT_DIR / 'data.json').stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
