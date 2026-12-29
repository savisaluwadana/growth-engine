"""Quick tests that need nothing running:  python3 -m unittest discover tests/unit"""
import base64
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp())
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))
(work / "env").write_text("DASHBOARD_KEY=secret-dashboard\nPOSTIZ_API_KEY=secret-postiz\nLLM_API_KEY=secret-llm\nLLM_MODEL=a/model\nLLM_BASE_URL=https://ai.test/v1/\n")

from growth import analytics, brands, config, context, crm, keeper, power, research, store  # noqa: E402
from growth.config import Problem, Settings  # noqa: E402

GOOD = {"slug": "a", "name": "A", "audience": "x", "offer": "x", "tone": "x", "postiz_group": "A"}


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


class Data(unittest.TestCase):
    def setUp(self):
        self.rows = store.Rows(Path(tempfile.mkdtemp()) / "x.db")

    def test_rows_keep_their_shape(self):
        brand = self.rows.add("brands", {"Slug": "a", "Name": "A", "Active": True})
        self.rows.add("briefs", {"Title": "සිංහල 'x\"; DROP TABLE briefs", "Brand": [brand["id"]], "Status": "draft"})
        idea = self.rows.list("briefs")[0]
        self.assertEqual((idea["Brand"][0]["id"], idea["Status"]["value"]), (brand["id"], "draft"))
        self.rows.change("briefs", idea["id"], {"Status": "approved"})
        self.assertEqual([(b["Status"]["value"], b["Title"]) for b in self.rows.list("briefs")], [("approved", idea["Title"])])
        for bad in ({"Nothing": 1}, {"Status": "published"}):
            with self.subTest(bad), self.assertRaises(Problem):
                self.rows.change("briefs", idea["id"], bad)

    def test_a_copy_is_made_once_a_day(self):
        self.assertTrue(self.rows.back_up())
        self.assertFalse(self.rows.back_up())

    def test_only_drafts_are_ever_made(self):
        code = (ROOT / "growth/posts.py").read_text()
        self.assertIn('"type": "draft"', code)
        self.assertNotRegex(code, r'"type": "(now|schedule)"')

    def test_a_note_holds_reasons_and_only_this_brand(self):
        a, b = (self.rows.add("brands", {"Slug": x, "Name": x.upper(), "Active": True}) for x in "ab")
        for brand, title, why in ((a, "Too loud", "No shouting, please"), (b, "Secret plan", "Not for us")):
            self.rows.add("briefs", {"Title": title, "Brand": [brand["id"]], "Status": "rejected", "Why not": why, "Approved at": store.now()})
        self.rows.note("approved something", "decision", b["id"], "You")
        for text in (context.for_model(self.rows, a), json.dumps(context.catch_up(self.rows, a, ""))):
            self.assertIn("No shouting", text)
            self.assertNotIn("Secret plan", text)
            self.assertNotIn("approved something", text)
        self.assertEqual(context.for_model(store.Rows(Path(tempfile.mkdtemp()) / "y.db"), a), "")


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


class Numbers(unittest.TestCase):
    def test_totals_become_what_was_new_each_day(self):
        today = date(2026, 12, 29)
        row = lambda day, views, post=1: {"id": day, "Content": [{"id": post}], "Measured on": f"2026-12-{day}", "Views": str(views), "Clicks": None, "Replies": 0, "Likes": 0}  # noqa: E731
        new, first = analytics.gains([row(29, 150), row(27, 100), row(28, 90), row(29, 7, 2)], today)
        self.assertEqual(sorted((g[0], g[1], g[2]) for g in new), [(0, 1, 50), (0, 2, 7), (2, 1, 100)])
        self.assertEqual(first, {1: 2, 2: 0})


class Brain(unittest.TestCase):
    """The hub decides, a stand-in for Docker obeys, and a clock that we move ourselves."""

    def setUp(self):
        for name in ("power.json", "queue.json", "wanted.json", "keeper.json", "habits.json"):
            (config.STATE_DIR / name).unlink(missing_ok=True)
        self.now, self.up, self.done, self.posts, self.broken, self.free, self.log = 1_800_000_000.0, {"hub"}, [], [], False, 60, []
        self.start()
        self.keeper = keeper.Keeper(self.docker, lambda: self.now, lambda *_, **__: None, lambda: self.free)
        real = power.request
        power.request = self.postiz
        self.addCleanup(setattr, power, "request", real)

    def start(self):
        self.power = power.Power(Settings(), lambda: self.now, self.log.append)

    def docker(self, what, *more, timeout=0):
        if what == "ps":
            return "\n".join(json.dumps({"Service": s, "State": "running", "Health": ""}) for s in self.up)
        services = {s for s in more if s[0] != "-" and s != "60"}
        self.done.append((what, services))
        self.up = self.up | services if what == "up" else self.up - services
        return ""

    def postiz(self, *_, **__):
        if self.broken:
            raise OSError("away")
        date = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")  # noqa: E731
        return {"posts": [{"publishDate": date(t), "state": s} for t, s in self.posts]}

    def running(self):
        return {p for p in power.PARTS if set(power.PARTS[p]["services"]) <= self.up}

    def go(self, minutes, **work):
        """Work is part=how many seconds ago it came in."""
        for _ in range(int(minutes * 6)):
            self.now += 10
            self.keeper.round()
            self.power.decide({p: {"why": "x", "first": self.now - ago, "last": self.now - ago} for p, ago in work.items()})
        self.keeper.round()
        return self.running()

    def test_only_what_is_needed_runs_and_then_sleeps(self):
        self.assertEqual(self.go(15), set())
        self.assertEqual(self.go(1, makers=600), {"makers"})
        self.assertEqual(self.go(0.5), {"makers"})  # a moment, in case more comes
        self.assertEqual(self.go(1), set())
        self.assertIn("hub", self.up)
        self.assertTrue(any("woke up. x" in line for line in self.log) and any("went to sleep. Nothing left" in line for line in self.log))

    def test_it_collects_approvals_but_never_waits_long(self):
        ideas = [self.now]
        for n in range(40):  # an approval every 20 seconds
            self.now += 10
            ideas += [self.now] if n % 2 else []
            self.power.decide({"makers": {"why": "x", "first": ideas[0], "last": ideas[-1]}})
            if "makers" in self.power.awake:
                break
            self.assertIn("more approvals", self.power.why["makers"])
        self.assertTrue(170 <= self.now - ideas[0] <= 190)

    def test_files_first_and_then_postiz(self):
        self.queue_is_read()
        self.assertEqual(self.go(5, makers=100, posting=100), {"makers"})
        self.assertIn("until all pictures", self.power.why["posting"])
        self.assertEqual(self.go(0.4, posting=100), {"makers", "posting"})
        self.assertEqual(self.go(2, posting=100), {"posting"})
        self.assertEqual(self.go(2, makers=100, posting=1300), {"makers", "posting"})  # but not for ever

    def test_low_memory_means_one_at_a_time(self):
        self.free = 9
        self.queue_is_read()
        self.power.choose("crm", "auto")
        self.power.holds.clear()
        self.assertEqual(self.go(3, makers=100, crm=100), {"makers"})
        self.assertIn("Memory is low", self.power.why["crm"])
        self.assertEqual(self.go(3, crm=100), {"crm"})
        self.assertEqual(self.power.stay("posting"), 120)

    def test_it_learns_when_you_come_and_how_long_you_stay(self):
        morning = datetime.fromtimestamp(self.now).astimezone().replace(hour=9, minute=5, second=0).timestamp()
        for day in range(9):
            for visit in range(2):
                self.now = morning + day * 86400 + visit * 1000
                self.power.wake("posting", you=True)
        self.assertGreater(self.power.stay("posting"), 1000)
        self.power.holds.clear()
        self.queue_is_read()
        self.now = morning + 9 * 86400 - 3600
        self.assertEqual(self.go(1), set())
        self.now = morning + 9 * 86400 - 600
        self.queue_is_read()
        self.assertEqual(self.go(1), {"posting"})
        self.assertIn("usually", self.power.why["posting"])
        self.start()  # and it still knows after a restart
        self.assertGreater(self.power.stay("posting"), 1000)

    def queue_is_read(self):
        self.power.queue = {"read": self.now, "next": None, "waiting": False}

    def test_it_wakes_before_a_scheduled_post_and_waits_until_it_is_out(self):
        self.go(2, posting=600)
        out = self.now + 3 * 3600
        self.posts = [(out, "QUEUE")]
        self.assertEqual(self.go(20), set())
        while self.now < out - 660:
            self.assertEqual(self.go(1), set())
        self.assertEqual(self.go(3), {"posting"})
        self.assertEqual(self.go(20), {"posting"})  # past its time, but Postiz still says it waits
        self.posts = [(out, "PUBLISHED")]
        self.assertEqual(self.go(25), set())

    def test_a_slow_computer_wakes_earlier(self):
        self.power.habits = {"starts": {"posting": [300, 310, 290]}}
        self.assertEqual(self.power.early(), 900)

    def test_when_the_schedule_cannot_be_read_postiz_stays_awake(self):
        self.go(2, posting=600)
        self.broken = True
        self.assertEqual(self.go(60), {"posting"})

    def test_a_silent_hub_or_a_stopped_platform_changes_nothing(self):
        self.go(2, posting=600)
        self.now += 600
        self.keeper.round()
        self.assertIn("postiz", self.up)
        self.up = set()
        self.assertEqual(self.keeper.round(), "stopped")
        self.assertEqual(self.up, set())

    def test_off_stays_off_and_an_unknown_name_is_ignored(self):
        self.queue_is_read()
        with self.assertRaises(Problem):
            self.power.wake("crm")
        self.power.choose("crm", "auto")
        self.assertEqual(self.go(14), {"crm"})
        self.power.choose("crm", "off")
        self.assertEqual(self.go(1, crm=600), set())
        config.save_private("wanted.json", {"at": self.now, "awake": ["hub", "../../x", "rm"]})
        self.done.clear()
        self.keeper.round()
        self.assertEqual(self.done, [])

    def test_postiz_is_not_asked_too_often(self):
        asked, real = [], self.postiz
        power.request = lambda *a, **k: (asked.append(1), real())[1]
        self.posts = [(self.now + 5 * 86400, "QUEUE")]
        self.power.choose("posting", "on")
        self.go(60)
        self.assertLess(len(asked), 40)  # Postiz allows 90 in an hour, and making drafts needs some too


class Customers(unittest.TestCase):
    def test_a_key_says_its_workspace(self):
        body = base64.urlsafe_b64encode(json.dumps({"workspaceId": "w1", "type": "API_KEY"}).encode()).decode().rstrip("=")
        self.assertEqual(crm.workspace_of(f"a.{body}.c"), "w1")
        for bad in ("", "a.b.c", "sk-123"):
            with self.assertRaises(Problem):
                crm.workspace_of(bad)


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
