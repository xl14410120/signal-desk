#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fetch_rank


SAMPLE = '''
<article class="Box-row">
  <h2><a href="/acme/widgets"><span>acme / </span>widgets</a></h2>
  <p>A useful widget toolkit.</p>
  <span class="repo-language-color" style="background-color: #3572A5"></span>
  <span itemprop="programmingLanguage">Python</span>
  <a href="/acme/widgets/stargazers">12,345</a>
  <a href="/acme/widgets/forks">678</a>
  <span>1,234 stars this week</span>
</article>
'''


class FetchRankTests(unittest.TestCase):
    def test_parse_trending_fields(self):
        items = fetch_rank.parse_trending("weekly", SAMPLE)
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["fullName"], "acme/widgets")
        self.assertEqual(item["stars"], 12345)
        self.assertEqual(item["forks"], 678)
        self.assertEqual(item["periodStars"], 1234)
        self.assertEqual(item["language"], "Python")
        self.assertTrue(item["growthExact"])

    def test_categories_are_multi_label(self):
        item = {
            "fullName": "acme/agent-skill",
            "description": "An MCP security audit tool",
            "topics": ["agent", "mcp"],
            "tags": [],
        }
        cats = fetch_rank.categories(item)
        self.assertIn("Skills/MCP工具", cats)
        self.assertIn("AI/智能体", cats)
        self.assertIn("安全/审计", cats)

    def test_statuses_do_not_claim_production_without_license(self):
        item = {"createdAt": "2020-01-01", "pushedAt": fetch_rank.date.today().isoformat(), "license": "", "description": "", "topics": []}
        self.assertNotIn("生产可用", fetch_rank.statuses(item, 10))

    def test_period_growth_does_not_leak_between_windows(self):
        trending = [{
            "fullName": "acme/current", "owner": "acme", "name": "current",
            "stars": 1000, "periodStars": 100, "growthSource": "trending",
            "description": "Current", "topics": [], "tags": [], "rank": 1,
        }]
        pool = {
            "acme/current": trending[0],
            "acme/other": {
                "fullName": "acme/other", "owner": "acme", "name": "other",
                "stars": 9000, "periodStars": 50000, "growthSource": "trending",
                "description": "Other", "topics": [], "tags": [], "rank": 1,
            },
        }
        with patch.object(fetch_rank, "closest_snapshot", return_value={}), patch.object(fetch_rank, "previous_ranks", return_value={}):
            result = fetch_rank.build_period("daily", pool, trending, {})
        self.assertEqual(result["items"][0]["fullName"], "acme/current")
        other = next(item for item in result["items"] if item["fullName"] == "acme/other")
        self.assertEqual(other["periodStars"], 0)
        self.assertFalse(other["growthExact"])

    def test_repository_created_inside_window_counts_all_stars(self):
        created = fetch_rank.now_cn().date().isoformat()
        trending = [{
            "fullName": "acme/new", "owner": "acme", "name": "new",
            "stars": 321, "periodStars": 0, "growthSource": "snapshot",
            "createdAt": created, "description": "A new MCP server",
            "topics": ["mcp"], "tags": [], "rank": 1,
        }]
        with patch.object(fetch_rank, "closest_snapshot", return_value={}), patch.object(fetch_rank, "previous_ranks", return_value={}):
            result = fetch_rank.build_period("daily", {}, trending, {})
        item = result["items"][0]
        self.assertEqual(item["periodStars"], 321)
        self.assertEqual(item["growthSource"], "created-window")
        self.assertIn("MCP Server", item["functionTags"])

    def test_cache_ttl(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_data = fetch_rank.DATA
            fetch_rank.DATA = Path(tmp)
            try:
                fetch_rank.write_json(Path(tmp) / "meta.json", {"updatedAt": fetch_rank.iso_now()})
                self.assertTrue(fetch_rank.cache_is_fresh(False))
                self.assertFalse(fetch_rank.cache_is_fresh(True))
            finally:
                fetch_rank.DATA = old_data

    def test_archive_is_used_as_period_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_data = fetch_rank.DATA
            fetch_rank.DATA = Path(tmp)
            try:
                fetch_rank.write_json(Path(tmp) / "archive" / "daily" / "2026-11-29.json", {
                    "date": "2026-11-29",
                    "items": [{"fullName": "acme/widgets", "stars": 1000}],
                })
                baseline = fetch_rank.closest_snapshot(fetch_rank.date(2026, 11, 29), period="daily")
                self.assertEqual(baseline, {"acme/widgets": 1000})
            finally:
                fetch_rank.DATA = old_data

    def test_html_refresh_reads_embedded_metrics(self):
        page = '''<script type="application/json">
        {"stargazerCount":12345,"forksCount":678,"watcherCount":42,
         "defaultBranch":"main","createdAt":"2026-01-02T03:04:05.000Z",
         "ownerAvatar":"https://avatars.githubusercontent.com/u/1?v=4",
         "description":"A useful toolkit","spdxId":"MIT"}
        </script>'''
        item = {"fullName": "acme/widgets", "url": "https://github.com/acme/widgets"}
        with patch.object(fetch_rank, "request_text", return_value=page):
            refreshed = fetch_rank.refresh_repository_html(item)
        self.assertEqual(refreshed["stars"], 12345)
        self.assertEqual(refreshed["forks"], 678)
        self.assertEqual(refreshed["createdAt"], "2026-01-02")
        self.assertEqual(refreshed["license"], "MIT")

    def test_commit_feed_parser(self):
        import build_site
        feed = '''<feed><entry><updated>2026-11-30T10:00:00Z</updated>
        <title>Fix ranking &amp; cache</title></entry></feed>'''
        parsed = build_site.parse_commit_feed(feed)
        self.assertEqual(parsed["latestCommitAt"], "2026-11-30T10:00:00Z")
        self.assertEqual(parsed["latestCommitMessage"], "Fix ranking & cache")


if __name__ == "__main__":
    unittest.main()
