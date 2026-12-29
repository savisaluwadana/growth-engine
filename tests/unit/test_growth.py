"""Quick tests that need nothing running:  python3 -m unittest discover tests/unit"""
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp())
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"))
(work / "env").write_text("DASHBOARD_KEY=secret-dashboard\nPOSTIZ_API_KEY=secret-postiz\nLLM_API_KEY=secret-llm\nLLM_MODEL=a/model\nLLM_BASE_URL=https://ai.test/v1/\n")

from growth import analytics, baserow, brands, config, research, workflow  # noqa: E402
from growth.config import Problem, Settings  # noqa: E402

GOOD = {"slug": "a", "name": "A", "audience": "x", "offer": "x", "tone": "x", "postiz_group": "A"}
STATE = {"token": "secret-baserow", "tables": {t: i for i, t in enumerate(baserow.TABLES, 1)},
         "options": {"briefs": {"approved": 11}, "content": {"drafted": 12}}}


class Brands(unittest.TestCase):
    def test_the_real_files_are_valid(self):
        self.assertGreaterEqual(len(brands.load()), 2)

    def test_mistakes_are_found(self):
        for change in ({"slug": "b"}, {"tone": " "}, {"typo": 1}, {"facts": [""]},
                       {"channels": [{"platform": "myspace"}]}, {"look": {"accent": "red"}}, {"look": {"font": "a';}"}}, {"sales": {"typo": 1}}, {"sound": {"voice": "ef_dora"}},
                       {"sound": {"music": "../secret.mp3"}}, {"sound": {"music": "missing.mp3"}}, {"language": "Sinhala", "sound": {"voice": "af_heart"}}, {"channels": [{"platform": "x"}, {"platform": "x"}]},
                       {"research": {"sources": ["facebook"]}}, {"research": {"searches": ["q"] * 6}}):
            with self.subTest(change):
                self.assertTrue(brands.check({**GOOD, **change}, "a"))
        self.assertEqual(brands.check(GOOD, "a"), [])
        self.assertEqual(brands.check({**GOOD, "language": "Sinhala", "sound": {"voice": "none", "music": "calm"}}, "a"), [])

    def test_two_brands_cannot_share_a_channel(self):
        folder = Path(tempfile.mkdtemp())
        for slug in ("a", "b"):
            lines = [f'{k} = "{slug if k == "slug" else v}"' for k, v in GOOD.items()]
            (folder / f"{slug}.toml").write_text("\n".join(lines + ["[[channels]]", 'platform = "x"', 'postiz_channel_id = "same"']))
        with self.assertRaisesRegex(Problem, "used by both"):
            brands.load(folder)


    def test_saving_a_brand_keeps_every_value(self):
        folder = Path(tempfile.mkdtemp())
        for brand in brands.load():
            brand = {**brand, "facts": ['He said "yes" \\ no', "සිංහල", "line\nbreak"], "channels": [{"platform": "x", "postiz_channel_id": brand["slug"]}]}
            brands.write(brand, folder)
            self.assertEqual(next(b for b in brands.load(folder) if b["slug"] == brand["slug"]), brand)
        with self.assertRaises(Problem):
            brands.write({**GOOD, "slug": "../bad"}, folder)
        self.assertEqual(len(list(folder.iterdir())), 2)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.flow = workflow.build(Settings(), STATE)

    def test_it_is_off_and_holds_no_secrets(self):
        self.assertFalse(self.flow["active"])
        self.assertNotIn("secret-", json.dumps(self.flow))
        self.assertNotRegex(json.dumps(self.flow), r"__[A-Z_]+__")  # a placeholder that nobody filled in

    def test_every_link_points_to_a_node(self):
        names = [n["name"] for n in self.flow["nodes"]]
        self.assertEqual(len(names), len(set(names)))
        targets = {t["node"] for s in self.flow["connections"].values() for o in s["main"] for t in o}
        self.assertLessEqual(targets | self.flow["connections"].keys(), set(names))
        self.assertEqual(set(names) - targets, {"Every 2 minutes", "Run now"})

    def test_only_drafts_and_no_retry_when_creating_one(self):
        create = next(n for n in self.flow["nodes"] if n["name"] == "Create Postiz draft")
        self.assertNotIn("retryOnFail", create)
        self.assertIn("type: 'draft'", (ROOT / "workflows/src/caption_ready.js").read_text())


class Keys(unittest.TestCase):
    def test_a_key_from_the_app_wins_and_can_be_removed(self):
        settings = Settings()
        settings.save_keys({"POSTIZ_API_KEY": "from-the-app"})
        self.assertEqual(Settings().get("POSTIZ_API_KEY"), "from-the-app")
        self.assertEqual((config.STATE_DIR / "keys.json").stat().st_mode & 0o077, 0)
        settings.save_keys({"POSTIZ_API_KEY": ""})
        self.assertEqual(Settings().get("POSTIZ_API_KEY"), "secret-postiz")
        with self.assertRaises(Problem):
            settings.save_keys({"HUB_TOKEN": "x"})

    def test_n8n_holds_no_ai_or_posting_key(self):
        saved = json.dumps(workflow.credentials(Settings(), STATE))
        for secret in ("secret-llm", "secret-postiz", "secret-dashboard"):
            self.assertNotIn(secret, saved)


class Numbers(unittest.TestCase):
    def test_totals_become_what_was_new_each_day(self):
        today = date(2026, 12, 29)
        row = lambda day, views, post=1: {"id": day, "Content": [{"id": post}], "Measured on": f"2026-12-{day}", "Views": str(views), "Clicks": None, "Replies": 0, "Likes": 0}  # noqa: E731
        new, first = analytics.gains([row(29, 150), row(27, 100), row(28, 90), row(29, 7, 2)], today)
        self.assertEqual(sorted((g[0], g[1], g[2]) for g in new), [(0, 1, 50), (0, 2, 7), (2, 1, 100)])
        self.assertEqual(first, {1: 2, 2: 0})


class Research(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((ROOT / "tests/fixtures/last30days.json").read_text())

    def test_findings_have_links_and_no_repeats(self):
        found = research.findings(self.report)
        self.assertTrue(found)
        self.assertEqual(len(found), len({f["url"] for f in found}))
        self.assertTrue(all(f["url"].startswith("http") for f in found))

    def test_tracking_is_removed_and_odd_links_are_dropped(self):
        self.assertEqual(research.clean_url("https://Reddit.com/r/x/?utm_source=a&id=2#top"), "https://reddit.com/r/x?id=2")
        self.assertEqual(research.clean_url("javascript:alert(1)"), "")

    def test_a_new_report_format_is_refused(self):
        with self.assertRaises(Problem):
            research.findings({**self.report, "schema_version": "2.0"})


if __name__ == "__main__":
    unittest.main()
