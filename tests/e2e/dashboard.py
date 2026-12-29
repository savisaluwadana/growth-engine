"""Checks your own screens with a real Baserow. Postiz is a stand-in.

    GE_BASEROW_URL=... python3 tests/e2e/dashboard.py

Add --stay to keep it open with sample data, to look at it in a browser.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
if not os.environ.get("GE_BASEROW_URL"):
    sys.exit(__doc__)
work, PORT = Path(tempfile.mkdtemp(prefix="growth-dash-")), int(os.environ.get("DASH_PORT", "8093"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"))
import fakes  # noqa: E402
from growth import baserow, brands, dashboard, hub  # noqa: E402
from growth.config import Settings, save_state  # noqa: E402

shutil.copytree(ROOT / "brands", work / "brands")
brands.ROOT = dashboard.ROOT = work
passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:600]}]" if not condition else ""), flush=True)


postiz = fakes.postiz([{"id": "ig1", "name": "Travenzo shop", "identifier": "instagram", "customer": {"name": "Travenzo"}},
                       {"id": "li1", "name": "Into The Prompt", "identifier": "linkedin", "customer": {"name": "Into The Prompt"}}])
os.environ["GE_POSTIZ_URL"] = postiz.url
(work / "env").write_text(f"BASEROW_EMAIL=dash-{os.getpid()}@example.com\nBASEROW_PASSWORD=dash-password-123\nHUB_TOKEN=nod-key\nDASHBOARD_KEY=my-key\n"
                          f"POSTIZ_API_KEY=test-postiz-key\nLLM_API_KEY=k\nLLM_MODEL=m\nHUB_PORT={PORT}\n")
settings = Settings()

# An older table without the "rejected" choice, to check the upgrade.
new = baserow.TABLES["briefs"][3]
baserow.TABLES["briefs"][3] = baserow.select("Status", draft="gray", approved="blue", drafted="green", error="red")
state = baserow.Admin(settings).set_up()
old = dict(state["options"]["briefs"])
baserow.TABLES["briefs"][3] = new
state = baserow.Admin(settings).set_up(state)
save_state(state)
print("Setup")
expect("an older table gets the new choice and keeps the old ones", {**old, "rejected": state["options"]["briefs"].get("rejected")} == state["options"]["briefs"]
       and state["options"]["briefs"]["rejected"], state["options"]["briefs"])
rows = baserow.Rows(settings, state)
brands.sync(rows, brands.load())
ids = {r["Slug"]: r["id"] for r in rows.list("brands")}
T, P = "travenzo", "into-the-prompt"
server = ThreadingHTTPServer(("127.0.0.1", PORT), hub.handler(hub.Hub()))
threading.Thread(target=server.serve_forever, daemon=True).start()
cookie = ""


def call(path, body=None, headers=None, raw=False):
    host = {"Host": f"localhost:{PORT}", "Content-Type": "application/json", "Cookie": cookie, **(headers or {})}
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", None if body is None else json.dumps(body).encode(), host)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as r:
            data = r.read()
            return (r.status, data, r.headers) if raw else (r.status, json.loads(data))
    except urllib.error.HTTPError as error:
        data = error.read()
        return (error.code, data, error.headers) if raw else (error.code, json.loads(data or b"{}"))


print("Signing in")
expect("the page opens and nothing is shown before you sign in", call("/", raw=True)[0] == 200 and call("/api/workspaces")[0] == 401)
expect("a wrong key and Nod's key are refused", call("/api/sign-in", {"key": "x"})[0] == 401 and call("/api/sign-in", {"key": "nod-key"})[0] == 401)
status, _, headers = call("/api/sign-in", {"key": "my-key"}, raw=True)
cookie = headers["Set-Cookie"].split(";")[0]
expect("your key works, and scripts cannot read the session", status == 200 and "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"])
expect("a changed session is refused", call("/api/workspaces", headers={"Cookie": cookie[:-2] + "00"})[0] == 401)
expect("other websites are refused", call("/api/new-workspace", {"name": "x"}, {"Origin": "https://bad.example"})[0] == 403
       and call("/api/workspaces", headers={"Host": "bad.example"})[0] == 403)
expect("Nod's key cannot approve anything here", call(f"/api/decide-brief/{T}", {}, {"Cookie": "", "Authorization": "Bearer nod-key"})[0] == 401)
expect("files outside the web folder are not served", call("/../.env", raw=True)[0] == 404 and call("/app.py", raw=True)[0] == 404)

print("Ideas")
one = call(f"/api/brief/{T}", {"title": "Night messages", "format": "carousel", "angle": "Orders get lost at night"})[1]["id"]
see = lambda slug=T: call(f"/api/workspace/{slug}")[1]  # noqa: E731
expect("a new idea waits for you", [b["status"] for b in see()["briefs"]] == ["draft"])
expect("it is not in another workspace", see(P)["briefs"] == [])
expect("another workspace cannot approve it", call(f"/api/decide-brief/{P}", {"id": one, "choice": "approve"})[0] == 400 and see()["briefs"][0]["status"] == "draft")
rows.change("briefs", one, {"Media": json.dumps([{"id": "1", "path": "http://localhost:4007/uploads/a.png"}]), "Media status": "ready"})
expect("finished pictures are shown", see()["briefs"][0]["files"] == [{"path": "http://localhost:4007/uploads/a.png", "video": False}])
call(f"/api/brief/{T}", {"id": one, "title": "Night messages", "format": "carousel", "angle": "A new angle"})
expect("changing the words drops the old pictures", see()["briefs"][0]["files"] == [] and see()["briefs"][0]["making"])
expect("approve works", call(f"/api/decide-brief/{T}", {"id": one, "choice": "approve"})[0] == 200 and see()["briefs"][0]["status"] == "approved")
expect("an approved idea cannot be edited", call(f"/api/brief/{T}", {"id": one, "title": "x", "format": "text", "angle": "y"})[0] == 400)
call(f"/api/decide-brief/{T}", {"id": one, "choice": "reject"})
expect("reject works, and you can bring it back", see()["briefs"][0]["status"] == "rejected" and call(f"/api/decide-brief/{T}", {"id": one, "choice": "restore"})[0] == 200)
long = call(f"/api/brief/{T}", {"title": "Talk", "format": "clips", "source_video": "https://example.com/v"})[1]["id"]
expect("a long video needs your permission tick", call(f"/api/decide-brief/{T}", {"id": long, "choice": "approve"})[0] == 400)

print("Workspaces")
status, made = call("/api/new-workspace", {"name": "Kandy Kitchen", "audience": "Home cooks", "offer": 'Weekly "boxes"', "tone": "Warm", "look": {"background": "#123456", "accent": "#ABCDEF"}})
expect("a new workspace is a file and a brand", status == 200 and (work / "brands/kandy-kitchen.toml").exists() and any(r["Slug"] == "kandy-kitchen" for r in rows.list("brands")), made)
expect("the same name twice is refused", call("/api/new-workspace", {"name": "kandy kitchen!", "audience": "a", "offer": "b", "tone": "c"})[0] == 400)
expect("a bad name cannot leave the folder", call("/api/new-workspace", {"name": "../../x", "audience": "a", "offer": "b", "tone": "c"})[1].get("slug") == "x")
before = (work / "brands/travenzo.toml").read_text()
expect("a mistake in the settings changes nothing", call(f"/api/settings/{T}", {"look": {"accent": "red"}})[0] == 400 and (work / "brands/travenzo.toml").read_text() == before)
channel = [{"platform": "instagram", "postiz_channel_id": "ig1"}]
expect("choosing a channel works", call(f"/api/settings/{T}", {"channels": channel, "facts": ["We are in Colombo."]})[0] == 200
       and any(r["Postiz channel ID"] == "ig1" and r["Active"] for r in rows.list("channels")))
expect("one channel cannot be in two workspaces", call(f"/api/settings/{P}", {"channels": channel})[0] == 400)
expect("the sales settings are kept", next(b for b in brands.load() if b["slug"] == T)["sales"]["industries"] == ["Clothing shop", "Fashion boutique"])
expect("the slug cannot change", call(f"/api/settings/{T}", {"slug": "other", "tone": "Kind"})[0] == 200 and not (work / "brands/other.toml").exists())

print("Findings and leads")
find = rows.add("evidence", {"Title": "f", "Status": "new", "Brand": [ids[T]], "Key": "k"})["id"]
expect("keep works", call(f"/api/decide-finding/{T}", {"id": find, "choice": "accepted"})[0] == 200 and see()["findings"][0]["status"] == "accepted")
person = rows.add("leads", {"Name": "Nimal", "Brand": [ids[T]], "Needs you": True, "Key": "p"})["id"]
count = lambda: next(w for w in call("/api/workspaces")[1]["workspaces"] if w["slug"] == T)["waiting"]  # noqa: E731
high = count()
expect("a finished lead leaves your list", call(f"/api/lead-done/{T}", {"id": person})[0] == 200 and count() == high - 1)
expect("the health check answers", {x["name"]: x["ready"] for x in call("/api/health")[1]}["Postiz key"] is True)
print(f"\n{passed} passed, {failed} failed")

if "--stay" in sys.argv:
    media = os.environ.get("SAMPLE", "")
    for r in rows.list("briefs"):
        rows.change("briefs", r["id"], {"Status": "rejected"})
    rows.change("evidence", find, {"Title": "Why people leave without buying", "Summary": "They wait too long for a price.", "Platform": "reddit"})
    rows.change("leads", person, {"Name": "Second Sample", "Company": "Sample Studio", "Stage": "new"})
    def brief(title, angle, form, status="draft", note="", files=()):
        return rows.add("briefs", {"Title": title, "Angle": angle, "Format": form, "Status": status, "Note": note, "Brand": [ids[T]],
                        "Media": json.dumps([{"id": str(i), "path": f"{media}/{f}"} for i, f in enumerate(files)]) if files else "", "Media status": "ready" if files else None})["id"]
    brief("Why shop owners lose orders at night", "Customers message late, get no answer and buy somewhere else. Show the first small step to fix it.", "carousel")
    brief("The three questions every customer asks", "Price, size and delivery. Answer them before anyone has to ask.", "video", files=["video.mp4"])
    brief("What happens when a customer wants a person", "Explain simply when an automatic answer should stop.", "carousel", "error", 'The carousel was stopped. It uses the banned claim "replace your staff".', ["slide-1-1.png", "slide-1-2.png", "slide-1-3.png"])
    brief("Five replies to keep ready", "Short answers that sound like you.", "image", "approved")
    for title, summary, platform, seen in (("Anyone else drowning in DMs at 11pm?", "A shop owner answers the same price question all evening and still misses orders.", "reddit", "2026-12-21"),
                                           ("How we handle size questions", "A small shop keeps a size chart ready and sends it first.", "youtube", "2026-12-18")):
        rows.add("evidence", {"Title": title, "Summary": summary, "Platform": platform, "Seen on": seen, "Engagement": "214 upvotes", "Source": "https://example.com/post", "Status": "new", "Brand": [ids[T]], "Key": title})
    rows.add("leads", {"Name": "Sample Person", "Company": "Example Boutique", "Stage": "talking", "Intent": "question", "Needs you": True, "Brand": [ids[T]], "Key": "s",
                       "Last reply": "This looks useful. Does it also work with our WhatsApp number?", "Updated": "2026-12-28T08:00:00Z"})
    for n, (title, views, clicks) in enumerate((("Answer the first question at once", 4210, 96), ("Stop typing the same price", 1875, 31))):
        rows.add("results", {"Title": title, "Views": views, "Clicks": clicks, "Replies": 12 - n * 5, "Likes": 240 - n * 150, "Measured on": "2026-12-28", "Brand": [ids[T]], "Key": f"r{n}"})
    print("Open for looking", flush=True)
    while True:
        time.sleep(60)
sys.exit(bool(failed))
