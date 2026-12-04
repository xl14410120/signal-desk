#!/usr/bin/env python3
"""Populate a local Chinese summary cache without making the website depend on a translation API."""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE = DATA / "translations.json"
ENDPOINT = "https://api.mymemory.translated.net/get"
USER_AGENT = "StarPulse-summary-cache/1.0"


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", text))


def shorten(text: str, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:") + "…"


def translate(text: str) -> str:
    query = urllib.parse.urlencode({"q": shorten(text), "langpair": "en|zh-CN"})
    request = urllib.request.Request(f"{ENDPOINT}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.load(response)
    translated = payload.get("responseData", {}).get("translatedText", "").strip()
    if not translated or payload.get("responseStatus") != 200:
        raise ValueError(f"translation failed: {payload.get('responseDetails', '')}")
    return translated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=40, help="maximum new translations in this run")
    parser.add_argument("--period", choices=("daily", "weekly", "monthly"), help="only process one period")
    args = parser.parse_args()

    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    periods = (args.period,) if args.period else ("daily", "weekly", "monthly")
    pending: list[tuple[str, str]] = []
    seen: set[str] = set()
    for period in periods:
        path = DATA / f"{period}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text())
        for item in payload.get("items", []):
            name = item.get("fullName")
            description = item.get("description", "")
            if not name or name in seen or name in cache or contains_cjk(description):
                continue
            seen.add(name)
            pending.append((name, description))

    created = 0
    for name, description in pending[: args.limit]:
        try:
            cache[name] = translate(description)
            created += 1
            print(f"[{created}] {name}: {cache[name]}")
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            print(f"failed {name}: {exc}")
        time.sleep(1.2)

    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1) + "\n")
    for period in periods:
        path = DATA / f"{period}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text())
        for item in payload.get("items", []):
            description = item.get("description", "")
            translated = cache.get(item.get("fullName"), "")
            if contains_cjk(description):
                item["summaryZh"] = description
                item["summaryIsTranslation"] = False
            elif translated:
                item["summaryZh"] = translated
                item["summaryIsTranslation"] = True
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"created {created}; cache size {len(cache)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
