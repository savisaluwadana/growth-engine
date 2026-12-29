"""Checks pictures, videos, clips, the tools for Nod, and sales, with the real apps where possible.

Real: HyperFrames, the voice and Sellbird. Stand-ins: Postiz, the AI model and OpenShorts. Start the video maker first (docker/video.mjs):

    GE_RENDER_URL=http://127.0.0.1:3060 python3 tests/e2e/parts.py
"""
import json
import os
import socket
import subprocess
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
if not os.environ.get("GE_RENDER_URL"):
    sys.exit(__doc__)
work = Path(tempfile.mkdtemp(prefix="growth-parts-"))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    HUB = s.getsockname()[1]
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))

import fakes  # noqa: E402
from growth import brands, hub, media, posts, results, sales, store  # noqa: E402
from growth.config import Settings  # noqa: E402

SHOP, NEWS = {"id": "g1", "name": "Test Shop"}, {"id": "g2", "name": "Test News"}
CHANNELS = [{"id": i, "name": i, "identifier": p, "customer": SHOP} for i, p in
            (("ig", "instagram"), ("x", "x"), ("yt", "youtube"), ("tt", "tiktok"))] + \
           [{"id": "li", "name": "li", "identifier": "linkedin", "customer": NEWS}]
BRANDS = [
    {"slug": "test-shop", "name": "Test Shop", "audience": "Shop owners", "offer": "Order help", "tone": "Friendly",
     "postiz_group": "Test Shop", "banned_claims": ["guaranteed sales"], "look": {"background": "#14213D", "accent": "#FCA311"},
     "channels": [{"platform": c["identifier"], "postiz_channel_id": c["id"]} for c in CHANNELS[:4]],
     "sales": {"sender_name": "Sam Test", "sender_email": "sam@shop.example", "website": "https://shop.example",
               "postal_address": "1 Test Road", "industries": ["Clothing shop"], "titles": ["Owner"],
               "places": {"Colombo": "6.9271,79.8612,20"}, "email_provider": "smtp"}},
    {"slug": "test-news", "name": "Test News", "audience": "AI learners", "offer": "A newsletter", "tone": "Clear",
     "postiz_group": "Test News", "channels": [{"platform": "linkedin", "postiz_channel_id": "li"}]},
]
passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:900]}]" if not condition else ""), flush=True)


postiz, llm, clips = fakes.postiz(CHANNELS), fakes.llm(), fakes.clips(b"\0\0\0\x18ftypmp42" + b"0" * 500)
os.environ.update(GE_POSTIZ_URL=postiz.url, GE_CLIPS_URL=clips.url, GE_HUB_URL=f"http://127.0.0.1:{HUB}")
(work / "env").write_text(f"HUB_TOKEN=test-hub-token\nDASHBOARD_KEY=test-dashboard-key\n"
                          f"HUB_PORT={HUB}\nPOSTIZ_API_KEY=test-postiz-key\nLLM_API_KEY=k\nLLM_MODEL=test-model\nLLM_BASE_URL={llm.url}\n")
settings = Settings()
rows, files = store.Rows(), {b["slug"]: b for b in BRANDS}
brands.sync(rows, BRANDS)
brand = {r["Slug"]: r["id"] for r in rows.list("brands")}
the_hub = hub.Hub()
the_hub._tools = hub.Tools(settings, rows)
server = ThreadingHTTPServer(("127.0.0.1", HUB), hub.handler(the_hub))
threading.Thread(target=server.serve_forever, daemon=True).start()


def brief(title, form, slug="test-shop", **more):
    return rows.add("briefs", {"Title": title, "Brand": [brand[slug]], "Angle": "Night messages get lost", "Status": "approved",
                               "Format": form, **more})["id"]


def get(row, table="briefs"):
    return next(r for r in rows.list(table) if r["id"] == row)


def go():
    """What the hub does while Postiz is awake."""
    go.output = ""

    def say(words):
        go.output += f"{words}\n"
    posts.captions(settings, rows, say=say)
    posts.deliver(settings, rows, say=say)
    return True


def make():
    return media.run(settings, rows, files, say=lambda t: print("   ", t[:300]))


print("Slides: HyperFrames, one picture for each scene")
one = brief("Night messages", "carousel")
expect("nothing goes to Postiz until the pictures are ready", go() and not postiz.posts and get(one)["Status"]["value"] == "approved")
make()
ready = get(one)
pictures = json.loads(ready["Media"]) if (ready["Media status"] or {}).get("value") == "ready" else []
shots = [(media.folder() / m["file"]).read_bytes() for m in pictures]
sizes = {(int.from_bytes(d[16:20]), int.from_bytes(d[20:24])) for d in shots}
expect("the files stay on this computer, and Postiz can sleep", not postiz.files)
expect("the slides are different pictures", len(set(shots)) == len(shots))
expect("five real PNG slides of 1080 x 1350", len(pictures) == 5 and sizes == {(1080, 1350)}, (ready["Note"], sizes))
expect("then the drafts are made", go() and get(one)["Status"]["value"] == "drafted", go.output[-900:])
by = {p["integration"]["id"]: p for p in postiz.posts}
expect("Instagram gets all slides in order", [m["path"].split("-")[2] for m in by["ig"]["image"]] == list("12345"), by.get("ig"))
expect("X takes four at most, so it gets the first slide", [m["path"].split("-")[2] for m in by["x"]["image"]] == ["1"])
expect("video-only channels are left out", set(by) == {"ig", "x"}, set(by))
if os.environ.get("KEEP"):
    for name, data in postiz.files.items():
        (Path(os.environ["KEEP"]) / name).write_bytes(data)

print("Videos: HyperFrames")
postiz.posts.clear(); postiz.files.clear()
two = brief("Night video", "video")
make()
video = next((path.read_bytes() for path in media.folder().glob("video-*.mp4")), b"")
(work / "v.mp4").write_bytes(video)
probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_name,width,height,duration", "-of", "json",
                        str(work / "v.mp4")], capture_output=True, text=True).stdout
stream = (json.loads(probe or "{}").get("streams") or [{}])[0]
expect("a real 1080 x 1920 H.264 video", (stream.get("codec_name"), stream.get("width"), stream.get("height")) == ("h264", 1080, 1920)
       and 8 < float(stream["duration"]) < 40, (stream, get(two)["Note"]))
if os.environ.get("KEEP"):
    (Path(os.environ["KEEP"]) / "video.mp4").write_bytes(video)
expect("all four channels get the video", go() and {p["integration"]["id"] for p in postiz.posts} == {"ig", "x", "yt", "tt"}, go.output[-900:])
expect("still only drafts", {r["type"] for r in postiz.requests} == {"draft"})



def sound(data):
    """Loudness of a video in LUFS, or None when it has no sound."""
    (work / "s.mp4").write_bytes(data)
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(work / "s.mp4"), "-map", "0:a?", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return float(out.rsplit("I:", 1)[1].split()[0]) if "I:" in out else None


print("Sound")
level = sound(video)
expect("the video has a voice and music at a normal level", level is not None and -19 < level < -12, level)
scenes = [{"title": "One", "text": ""}, {"title": "Two", "text": ""}]
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=440:duration=2", str(work / "mine.mp3")], check=True)
(work / "music").mkdir()
(work / "mine.mp3").rename(work / "music/mine.mp3")
media.ROOT, root = work, media.ROOT
own = sound(media.make_video(settings, scenes, "T", brands.LOOK, {"voice": "none", "music": "mine.mp3", "effects": False}, "Sinhala"))
media.ROOT = root
expect("your own short track is repeated under the whole video", own is not None and -19 < own < -12, own)
expect("sound can be switched off", sound(media.make_video(settings, scenes, "T", brands.LOOK, {"voice": "none", "music": "none", "effects": False}, "English")) is None)

print("Clips: OpenShorts")
postiz.posts.clear()
no = brief("No permission", "clips", **{"Source video": "https://example.com/talk.mp4"})
make()
expect("it asks if you may use the video", get(no)["Status"]["value"] == "error" and not clips.jobs, get(no)["Note"])
long = brief("My talk", "clips", **{"Source video": "https://example.com/talk.mp4", "I may use this video": True})
make(); make(); make(); make()
new = [b for b in rows.list("briefs") if "Good moment" in b["Title"]]
expect("one job, and one draft brief per clip", len(clips.jobs) == 1 and len(new) == 2 and all(b["Status"]["value"] == "draft" for b in new),
       (len(clips.jobs), len(new), get(long)["Note"]))
expect("nothing is posted until you approve a clip", go() and not postiz.posts)
rows.change("briefs", new[0]["id"], {"Status": "approved"})
expect("an approved clip becomes drafts", go() and len(postiz.posts) == 4 and "clip-" in postiz.posts[0]["image"][0]["path"], go.output[-600:])

print("Safety and failures")
llm.parts = [{"title": "Guaranteed   SALES for you", "text": ""}] * 5
bad = brief("Banned", "carousel")
make()
expect("a banned claim in a slide is stopped", get(bad)["Status"]["value"] == "error" and "banned claim" in get(bad)["Note"], get(bad)["Note"])
llm.parts = [{"title": "Fine", "text": "", "say": "You get guaranteed sales."}] * 4
bad = brief("Banned voice", "video")
make()
expect("a banned claim in the voice is stopped", "banned claim" in (get(bad)["Note"] or ""), get(bad)["Note"])
llm.parts = [{"title": "Read Test News", "text": ""}]
bad = brief("Other brand", "image")
make()
expect("another brand in a picture is stopped", "another brand" in (get(bad)["Note"] or ""), get(bad)["Note"])
llm.parts = None
calls = len(llm.calls)
right, os.environ["GE_RENDER_URL"] = os.environ["GE_RENDER_URL"], "http://127.0.0.1:9"
later = brief("Later", "image", "test-news")
broken = Settings()
media.run(broken, rows, files, say=lambda t: None); media.run(broken, rows, files, say=lambda t: None)
expect("a maker that is off makes the brief wait, and says why", get(later)["Status"]["value"] == "approved" and "Waiting" in get(later)["Note"])
os.environ["GE_RENDER_URL"] = right
make()
expect("it finishes later, and the AI is paid once for the words and once for the design", get(later)["Media status"]["value"] == "ready" and len(llm.calls) == calls + 2, len(llm.calls) - calls)

print("The hub: tools for Nod")


def post(path, body, **headers):
    call = urllib.request.Request(f"http://127.0.0.1:{HUB}{path}", json.dumps(body).encode() if not isinstance(body, bytes) else body, headers)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(call, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as error:
        return error.code, None


def tool(name, **arguments):
    out = post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}},
               Authorization="Bearer test-hub-token")[1]["result"]
    return out["isError"], out["content"][0]["text"]


ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
expect("no token, no access", post("/mcp", ping)[0] == 401)
expect("a website in your browser has no access", post("/mcp", ping, Authorization="Bearer test-hub-token", Origin="https://bad.example")[0] == 401)
before = len(rows.list("briefs"))
expect("Nod can suggest a brief", not tool("suggest_brief", brand="test-news", title="From Nod", angle="Three tips", format="text")[0])
made = [b for b in rows.list("briefs") if b["Title"] == "From Nod"]
expect("it is saved as a draft, never approved", len(made) == 1 and made[0]["Status"]["value"] == "draft")
expect("the same idea twice is saved once", "already" in tool("suggest_brief", brand="test-news", title="from nod", angle="x", format="text")[1]
       and len(rows.list("briefs")) == before + 1)
expect("Nod cannot set a status", tool("suggest_brief", brand="test-news", title="A", angle="b", format="text", status="approved")[0])
expect("one brand's list has nothing from another", "From Nod" not in tool("list_briefs", brand="test-shop")[1] and "From Nod" in tool("list_briefs", brand="test-news")[1])
expect("Nod can save a finding, as new", not tool("add_finding", brand="test-shop", title="Reel that works", summary="Shows the pain first",
       source="https://example.com/reel?utm_source=a", platform="instagram")[0] and "Reel that works" in tool("list_findings", brand="test-shop", status="new")[1])

print("Sellbird: the sales team")
sales.HOMES = work / "outreach"
home = sales.set_up(settings, files["test-shop"])
sales.set_up(settings, files["test-shop"])
check = subprocess.run([str(sales.tool("python")), "-c", """
from sellbird.config import load_config
from sellbird import events
import dotenv, os
dotenv.load_dotenv(os.environ["SELLBIRD_HOME"] + "/.env")
c = load_config()
print(c.channels.email.require_approval, c.channels.email.max_daily_sends, c.channels.linkedin.enabled, c.persona.company, repr(events.endpoint_problem(c.webhooks[0])))
"""], env=sales.environment(home), cwd=home, capture_output=True, text=True)
expect("real Sellbird accepts the settings, and every email needs your yes", check.stdout.strip() == "True 5 False Test Shop ''", check.stdout + check.stderr[-600:])
rows.add("evidence", {"Title": "t", "Summary": "Owners answer the same question all day", "Status": "accepted", "Brand": [brand["test-shop"]], "Key": "a1"})
rows.add("evidence", {"Title": "t", "Summary": "News readers feel lost", "Status": "accepted", "Brand": [brand["test-news"]], "Key": "a2"})
sales.share_problems(rows, "test-shop"); sales.share_problems(rows, "test-shop")
known = (home / "skills/product_knowledge.md").read_text()
expect("it learns this brand's problems once, and no other brand's", known.count("same question all day") == 1 and "News readers" not in known, known)
llm.reply = "They worry that customers will notice an automatic answer."
sent = subprocess.run([str(sales.tool("python")), "-c", """
import asyncio, dotenv, os
dotenv.load_dotenv(os.environ["SELLBIRD_HOME"] + "/.env")
from sellbird import events
from sellbird.config import load_config
from sellbird.models.prospect import Prospect
from sellbird.state import StateManager
async def main():
    state = StateManager(); await state.init_db()
    await events.deliver_pending(load_config(), state)  # the first round only notes the address
    await state.add_prospect(Prospect(first_name="Nimal", last_name="Perera", email="nimal@boutique.example", company="Boutique Lanka"))
    async with state._connect() as db:
        row = await (await db.execute("SELECT id FROM prospects")).fetchone()
        person = {"id": row[0], "name": "Nimal Perera", "email": "nimal@boutique.example", "company": "Boutique Lanka", "stage": "talking"}
        await state._insert_event(db, "reply.received", {"person": person, "intent": "objection", "text": "Will my customers know it is a bot? Nimal", "needs_you": True})
        await state._insert_event(db, "meeting.booked", {"person": person, "meeting": {"starts_at": "2027-01-05T10:00:00"}})
        await db.commit()
    print(await events.deliver_pending(load_config(), state))
asyncio.run(main())
"""], env={**sales.environment(home), "NO_PROXY": "localhost,127.0.0.1"}, cwd=home, capture_output=True, text=True)
leads = rows.list("leads")
expect("real Sellbird sends a new person, a reply and a meeting to one lead", "'delivered': 3" in sent.stdout and len(leads) == 1 and leads[0]["Needs you"]
       and leads[0]["Meeting"].startswith("2027-01-05") and leads[0]["Brand"][0]["value"] == "test-shop", (sent.stdout, sent.stderr[-700:], leads))
body = json.dumps({"type": "reply.received", "data": {"person": {"id": "z"}}}).encode()
t = str(int(time.time()))
import hashlib, hmac  # noqa: E402,E401
sign = hmac.new(sales.key_for(settings, "test-shop").encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
expect("one brand's Sellbird cannot write to another brand", post("/sellbird/test-news", body, **{"Sellbird-Signature": f"t={t},v1={sign}"})[0] == 401)
expect("a reply becomes a finding for you to accept", sales.learn(settings, rows) == 1 and sales.learn(settings, rows) == 0)
found = next(r for r in rows.list("evidence") if r["Platform"] == "sales reply")
expect("the finding is new and has no name in it", found["Status"]["value"] == "new" and "Nimal" not in json.dumps(found), found)
llm.reply = None

print("Results")
published = next(c for c in rows.list("content") if c["Channel"][0]["value"] == "test-shop:instagram")
postiz.analytics[published["Postiz post ID"]] = [{"label": "Views", "data": [{"total": "900", "date": "a"}, {"total": "300", "date": "b"}]},
                                                 {"label": "Likes", "data": [{"total": "41", "date": "b"}]}]
expect("only published posts get numbers", results.run(settings, rows) == 1 and results.run(settings, rows) == 1 and len(rows.list("results")) == 1)
expect("Nod can read what worked", '"views": 1200' in tool("get_results", brand="test-shop")[1] and tool("get_results", brand="test-news")[1] == "[]",
       tool("get_results", brand="test-shop")[1])

print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
