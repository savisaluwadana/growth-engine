"""End-to-end test: real Baserow and real n8n, with stand-ins for Postiz and the AI model.

You do not need this to use Growth Engine. It is for checking changes to the workflow.
It needs a throwaway Baserow at GE_BASEROW_URL and the "n8n" command (the version in compose.yaml):

    GE_BASEROW_URL=http://127.0.0.1:8100 python3 tests/e2e/run.py

It adds test rows, so never point it at the Baserow you really use.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
if not os.environ.get("GE_BASEROW_URL"):
    sys.exit(__doc__)
work = Path(tempfile.mkdtemp(prefix="growth-e2e-"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_N8N_LOCAL="1",
                  N8N_USER_FOLDER=str(work), N8N_DIAGNOSTICS_ENABLED="false", N8N_ENCRYPTION_KEY="e2e-only")

import fakes  # noqa: E402
from growth import baserow, brands, hub, research, workflow  # noqa: E402
from growth.config import Problem, Settings  # noqa: E402

CHANNELS = [
    {"id": "ig-shop", "name": "Shop IG", "identifier": "instagram", "customer": {"id": "g1", "name": "Test Shop"}},
    {"id": "li-shop", "name": "Shop LI", "identifier": "linkedin", "customer": {"id": "g1", "name": "Test Shop"}},
    {"id": "li-news", "name": "News LI", "identifier": "linkedin", "customer": {"id": "g2", "name": "Test News"}},
]
BRANDS = [
    {"slug": "test-shop", "name": "Test Shop", "audience": "Shop owners", "offer": "Order help", "tone": "Friendly",
     "postiz_group": "Test Shop", "banned_claims": ["guaranteed sales"],
     "channels": [{"platform": "instagram", "postiz_channel_id": "ig-shop"},
                  {"platform": "linkedin", "postiz_channel_id": "li-shop"}]},
    {"slug": "test-news", "name": "Test News", "audience": "AI learners", "offer": "A newsletter", "tone": "Clear",
     "postiz_group": "Test News", "channels": [{"platform": "linkedin", "postiz_channel_id": "li-news"}]},
]
passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{detail}]" if not condition else ""), flush=True)


def go():
    """One run of the real workflow in real n8n. Returns True if it finished without an error."""
    done = subprocess.run(["n8n", "execute", f"--id={workflow.WORKFLOW_ID}"], capture_output=True, text=True)
    go.output = done.stdout + done.stderr
    return done.returncode == 0 and "Execution was successful" in go.output


postiz, llm = fakes.postiz(CHANNELS), fakes.llm()
(work / "env").write_text(f"BASEROW_EMAIL=e2e-{os.getpid()}@example.com\nBASEROW_PASSWORD=e2e-password-123\n"
                          f"HUB_TOKEN=test-hub-token\nDASHBOARD_KEY=test-dashboard-key\nPOSTIZ_API_KEY=test-postiz-key\nLLM_API_KEY=k\nLLM_MODEL=test-model\nLLM_BASE_URL={llm.url}\n")
os.environ["GE_POSTIZ_URL"] = postiz.url
settings = Settings()
server = ThreadingHTTPServer(("127.0.0.1", 0), hub.handler(hub.Hub()))  # n8n gets its keys here
os.environ["GE_HUB_URL"] = f"http://127.0.0.1:{server.server_port}"
threading.Thread(target=server.serve_forever, daemon=True).start()
settings.reload()

print("Setup")
state = baserow.Admin(settings).set_up()
again = baserow.Admin(settings).set_up(state)
expect("running setup twice changes nothing", state == again)
rows = baserow.Rows(settings, state)
brands.sync(rows, BRANDS)
brands.sync(rows, BRANDS)
brand = {r["Slug"]: r["id"] for r in rows.list("brands")}
expect("brands and channels are copied once", len(brand) == 2 and len(rows.list("channels")) == 3)
workflow.install(settings, state)
exported = work / "exported.json"
workflow.run_in_n8n(f"n8n export:workflow --id={workflow.WORKFLOW_ID} --output='{exported}'")
listed = json.loads(exported.read_text())
expect("the installed workflow is switched off", listed[0]["active"] is False)


def brief(title, brands_=("test-shop",), angle="Orders get lost in Instagram messages", status="approved"):
    return rows.add("briefs", {"Title": title, "Brand": [brand[b] for b in brands_], "Angle": angle, "Status": status})["id"]


def status(row):
    found = next(r for r in rows.list("briefs") if r["id"] == row)
    return found["Status"]["value"], found["Note"] or ""


print("Test 1: one approved brief becomes Postiz drafts")
brief("Not approved", status="draft")
expect("nothing approved means nothing happens", go() and not postiz.requests and not llm.calls, go.output[-600:])
one = brief("Lost orders")
expect("the run finishes", go(), go.output[-1500:])
expect("one draft per channel", sorted(p["integration"]["id"] for p in postiz.posts) == ["ig-shop", "li-shop"])
expect("everything is a draft, nothing is scheduled", {r["type"] for r in postiz.requests} == {"draft"})
expect("the brief is marked as drafted", status(one)[0] == "drafted", status(one))
content = rows.list("content")
expect("each Postiz ID is saved", {c["Postiz post ID"] for c in content} == {p["id"] for p in postiz.posts} and len(content) == 2)
expect("special characters are safe", "&amp; more" in postiz.posts[0]["content"] and "&lt;today&gt;" in postiz.posts[0]["content"])
expect("em dashes are removed", "—" not in postiz.posts[0]["content"])

print("Test 3: two brands in the same run do not mix")
postiz.posts.clear(); llm.calls.clear()
brief("Shop post", angle="Reply faster"); brief("News post", ("test-news",), "Three useful prompts")
expect("the run finishes", go(), go.output[-1500:])
by = {p["integration"]["id"]: p["content"] for p in postiz.posts}
expect("three drafts", len(postiz.posts) == 3, len(postiz.posts))
expect("each account gets its own brand's text", "Test Shop" in by.get("ig-shop", "") and "Reply faster" in by.get("li-shop", "")
       and "Test News" in by.get("li-news", "") and "Three useful prompts" in by.get("li-news", ""), by)
prompts = [c["messages"][0]["content"] for c in llm.calls]
expect("the AI never sees both brands", len(prompts) == 3 and not any("Test Shop" in p and "Test News" in p for p in prompts))

print("Safety checks")
postiz.posts.clear()
llm.reply = "Test Shop gives you GUARANTEED   sales!"
bad = brief("Banned claim")
go()
expect("a banned claim is stopped", status(bad)[0] == "error" and "banned claim" in status(bad)[1] and not postiz.posts, status(bad))
llm.reply = "Read Test News for tips."
bad = brief("Other brand")
go()
expect("naming another brand is stopped", status(bad)[0] == "error" and "another brand" in status(bad)[1] and not postiz.posts, status(bad))
llm.reply = None
rows.change("briefs", bad, {"Status": "approved"})
expect("after a fix, approving it again works", go() and status(bad) == ("drafted", "") and len(postiz.posts) == 2, status(bad))
postiz.posts.clear()
both, none, empty = brief("Two brands", ("test-shop", "test-news")), brief("No brand", ()), brief("No angle", angle="")
fine = brief("Still works", ("test-news",), "Good brief")
go()
expect("two brands, no brand or no angle is stopped", all(status(b)[0] == "error" for b in (both, none, empty)))
expect("a good brief in the same run still works", status(fine)[0] == "drafted" and len(postiz.posts) == 1, status(fine))
postiz.posts.clear()
postiz.channels[1]["customer"] = {"id": "g2", "name": "Test News"}
moved = brief("Wrong group")
go()
expect("a channel in the wrong Postiz group stops the whole brief",
       status(moved)[0] == "error" and "Postiz group" in status(moved)[1] and not postiz.posts, status(moved))
postiz.channels[1]["customer"] = {"id": "g1", "name": "Test Shop"}
postiz.refuse = True
refused = brief("Refused", ("test-news",), "Refuse me")
go()
expect("a refusal from Postiz is shown to the person", status(refused)[0] == "error" and "refused" in status(refused)[1], status(refused))
postiz.refuse = False

print("Test 4: Postiz fails and comes back")
postiz.posts.clear(); llm.calls.clear()
postiz.down = True
later = brief("Down", ("test-news",), "Postiz is down")
expect("the run stops with an error", not go())
expect("the brief stays approved and waits", status(later)[0] == "approved" and not postiz.posts, status(later))
postiz.down = False
expect("the next run finishes it once", go() and status(later)[0] == "drafted" and len(postiz.posts) == 1, go.output[-800:])
postiz.posts.clear(); llm.calls.clear()
postiz.lose_answer = True
lost = brief("Lost answer", ("test-news",), "The answer got lost")
expect("a lost answer stops the run", not go() and len(postiz.posts) == 1 and status(lost)[0] == "approved", (len(postiz.posts), status(lost)))
expect("the next run finds that draft and does not make a second one",
       go() and len(postiz.posts) == 1 and status(lost)[0] == "drafted", (len(postiz.posts), status(lost)))
expect("the saved caption is reused, so the AI is paid once", len(llm.calls) == 1, len(llm.calls))
rows.change("briefs", lost, {"Status": "approved"})
expect("approving the same brief again makes no copies", go() and len(postiz.posts) == 1 and status(lost)[0] == "drafted")

print("Research import")
report = json.loads((ROOT / "tests/fixtures/last30days.json").read_text())
items = research.findings(report)
llm.reply = json.dumps(["Buyers want lids that stay shut"] * len(items))
added, _ = research.save(rows, brand["test-news"], "test-news", items, settings)
expect("findings are saved as new", added == len(items) > 0 and all(
    r["Status"]["value"] == "new" and r["Brand"][0]["id"] == brand["test-news"] for r in rows.list("evidence")))
expect("each finding gets a summary in new words", all(r["Summary"].startswith("Buyers want") for r in rows.list("evidence")))
llm.reply = "not json"
expect("saving again adds nothing", research.save(rows, brand["test-news"], "test-news", items, settings) == (0, len(items)))
expect("another brand can keep the same link", research.save(rows, brand["test-shop"], "test-shop", items[:1], settings)[0] == 1)

print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
