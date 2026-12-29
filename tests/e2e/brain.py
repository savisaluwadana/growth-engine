"""Checks the whole chain by itself: you approve ideas, and the hub decides what wakes, in which order, and when all of it sleeps again.

Real: the hub, its brain, the keeper's rules and HyperFrames. Stand-ins: Docker, Postiz and the AI model. The waiting times are shortened.

    GE_RENDER_URL=http://127.0.0.1:3060 python3 tests/e2e/brain.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
if not os.environ.get("GE_RENDER_URL"):
    sys.exit(__doc__)
work = Path(tempfile.mkdtemp(prefix="growth-brain-"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))
import fakes  # noqa: E402
from growth import brands, dashboard, hub, keeper, power  # noqa: E402

power.SETTLE, power.PATIENCE, power.AFTER_WORK = 2, 8, 2
passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:1500]}]" if not condition else ""), flush=True)


postiz, llm = fakes.postiz([{"id": "ig", "name": "ig", "identifier": "instagram", "customer": {"id": "1", "name": "Shop"}}]), fakes.llm()
os.environ["GE_POSTIZ_URL"] = postiz.url
(work / "env").write_text(f"HUB_TOKEN=t\nDASHBOARD_KEY=k\nPOSTIZ_API_KEY=test-postiz-key\nLLM_API_KEY=k\nLLM_MODEL=m\nLLM_BASE_URL={llm.url}\n")
brands.ROOT = work
(work / "brands").mkdir()
brands.write({"slug": "shop", "name": "Shop", "audience": "a", "offer": "o", "tone": "t", "postiz_group": "Shop", "active": True, "facts": [], "banned_claims": [],
              "channels": [{"platform": "instagram", "postiz_channel_id": "ig"}]})
the_hub = hub.Hub()
rows, screens, up, history = the_hub.rows(), dashboard.Dashboard(the_hub), {"hub"}, []


def docker(what, *more, timeout=0):
    global up
    if what == "ps":
        return "\n".join(json.dumps({"Service": s, "State": "running", "Health": ""}) for s in up)
    names = {s for s in more if s[0] != "-" and not s.isdigit()}
    up = up | names if what == "up" else up - names
    postiz.down = "postiz" not in up  # asleep means that it really does not answer
    history.append(tuple(sorted(p for p, a in power.PARTS.items() if set(a["services"]) <= up)))
    return ""


helper = keeper.Keeper(docker, time.time, lambda *_, **__: None, lambda: 60)
postiz.down = True


def live(until, seconds=240):
    end = time.time() + seconds
    while time.time() < end:
        helper.round()
        the_hub.once()
        if until():
            return True
        time.sleep(0.3)
    return False


asleep = lambda: up == {"hub"}  # noqa: E731
quiet = lambda: asleep() and not the_hub.power.awake  # noqa: E731
status = lambda: [r["Status"]["value"] for r in rows.list("briefs")]  # noqa: E731

print("At the start")
expect("Postiz wakes once to read the schedule, then everything sleeps", live(lambda: bool(the_hub.power.queue.get("read")) and quiet(), 60), (up, the_hub.power.why))
history.clear()
ideas = [screens.do_brief("shop", {"title": t, "format": "image", "angle": f"About {t}"})["id"] for t in ("One", "Two", "Three", "Four")]
the_hub.power.queue["read"] = time.time()

print("You approve three ideas and reject one")
for n in ideas[:3]:
    screens.do_decide_brief("shop", {"id": n, "choice": "approve"})
screens.do_decide_brief("shop", {"id": ideas[3], "choice": "reject", "why": "Too salesy"})
expect("all three become drafts and everything sleeps again", live(lambda: status()[:3] == ["drafted"] * 3 and quiet()), (status(), up, the_hub.power.why, the_hub.said))
steps = [h for n, h in enumerate(history) if n == 0 or h != history[n - 1]]
expect("the video maker started once and Postiz started once", sum(a == ("makers",) for a in steps) == 1 and sum(a == ("posting",) for a in steps) == 1, steps)
expect("Postiz came after the pictures", steps.index(("makers",)) < next(n for n, h in enumerate(steps) if "posting" in h), steps)
expect("three drafts, nothing published", len(postiz.posts) == 3 and {r["type"] for r in postiz.requests} == {"draft"})
told = [e["Text"] for e in rows.list("events")]
expect("the history says what happened and why", any("Pictures and videos woke up. Making" in t and "2 more" in t for t in told) and any("Postiz woke up. Putting" in t for t in told)
       and any("went to sleep. Nothing left" in t for t in told) and any("Too salesy" in t for t in told), told)

print("The next idea")
llm.calls.clear()
more = screens.do_brief("shop", {"title": "Five", "format": "text", "angle": "A text"})["id"]
history.clear()
screens.do_decide_brief("shop", {"id": more, "choice": "approve"})
expect("a text post never wakes the video maker", live(lambda: status()[-1] == "drafted" and quiet(), 60) and not any("makers" in h for h in history), (status(), history))
expect("the AI was told why you rejected the last one", llm.calls and all("Too salesy" in json.dumps(c) for c in llm.calls), len(llm.calls))
expect("the data is copied every day", len(list((work / "state/backups").glob("*.db"))) == 1)
print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
