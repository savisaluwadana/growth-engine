"""Checks both ways to write: the AI model with a key, and an AI app (Claude Code or Codex) through MCP.

Real: HyperFrames. Stand-ins: Postiz and the AI model.

    GE_RENDER_URL=http://127.0.0.1:3060 python3 tests/e2e/writers.py

KEEP=folder saves the videos. STAY=1 keeps the hub running with an approved idea, so you can connect a real AI app to it.
"""
import base64
import json
import os
import re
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
work = Path(tempfile.mkdtemp(prefix="growth-writers-"))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    HUB = int(os.environ.get("HUB_AT") or s.getsockname()[1])
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))

import fakes  # noqa: E402
from growth import brands, hub, media, posts, store  # noqa: E402
from growth.config import Settings  # noqa: E402

DESIGN = Path(__file__).parent / "design"
CSS, SCENES = (DESIGN / "night.css").read_text(), json.loads((DESIGN / "scenes.json").read_text())
CHANNELS = [{"id": i, "name": i, "identifier": p, "customer": {"id": n, "name": n}} for i, p, n in
            (("ig", "instagram", "Test Shop"), ("yt", "youtube", "Test Shop"), ("li", "linkedin", "Test News"))]
passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:900]}]" if not condition else ""), flush=True)


postiz, llm = fakes.postiz(CHANNELS), fakes.llm()
os.environ.update(GE_POSTIZ_URL=postiz.url, GE_HUB_URL=f"http://127.0.0.1:{HUB}")


def use_env(key):
    (work / "env").write_text(f"HUB_TOKEN=test-hub-token\nDASHBOARD_KEY=test-dashboard-key\nHUB_PORT={HUB}\n"
                              f"POSTIZ_API_KEY=test-postiz-key\n" + (f"LLM_API_KEY=k\nLLM_MODEL=test-model\nLLM_BASE_URL={llm.url}\n" if key else ""))
    return Settings()


settings = use_env(True)
rows = store.Rows()
brands.ROOT = work
(work / "brands").mkdir()


def shop(**ai):
    """Writes the two brand files, as the settings page does."""
    brands.write({"slug": "test-shop", "name": "Test Shop", "audience": "Shop owners", "offer": "Order help", "tone": "Friendly", "postiz_group": "Test Shop", "active": True,
                  "facts": ["Open since 2019"], "banned_claims": ["guaranteed sales"], "look": {"background": "#14213D", "accent": "#FCA311"}, "ai": ai,
                  "channels": [{"platform": "instagram", "postiz_channel_id": "ig"}, {"platform": "youtube", "postiz_channel_id": "yt"}]})
    brands.write({"slug": "test-news", "name": "Test News", "audience": "Learners", "offer": "A newsletter", "tone": "Clear", "postiz_group": "Test News", "active": True,
                  "facts": [], "banned_claims": [], "channels": [{"platform": "linkedin", "postiz_channel_id": "li"}]})
    brands.sync(rows, brands.load())


shop()
ids = {r["Slug"]: r["id"] for r in rows.list("brands")}
the_hub = hub.Hub()
the_hub._tools = hub.Tools(settings, rows)
the_hub._tools.power = the_hub.power
server = ThreadingHTTPServer(("127.0.0.1", HUB), hub.handler(the_hub))
threading.Thread(target=server.serve_forever, daemon=True).start()


def brief(title, form, status="approved", slug="test-shop"):
    return rows.add("briefs", {"Title": title, "Brand": [ids[slug]], "Angle": f"{title}: messages get lost", "Status": status, "Format": form})["id"]


def get(row):
    return next(r for r in rows.list("briefs") if r["id"] == row)


def make():
    media.tell(rows)
    return media.run(settings, rows, {b["slug"]: b for b in brands.load()}, say=lambda t: print("   ", t[:300]))


def drafts():
    """What the hub does while Postiz is awake."""
    posts.captions(settings, rows, say=lambda t: None)
    posts.deliver(settings, rows, say=lambda t: None)
    return True


def keep(name):
    newest = max(media.folder().glob("video-*.mp4"), key=lambda path: path.stat().st_mtime, default=None)
    data = newest.read_bytes() if newest else b""
    if os.environ.get("KEEP") and data:
        (Path(os.environ["KEEP"]) / name).write_bytes(data)
    (work / name).write_bytes(data)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0", str(work / name)], capture_output=True, text=True).stdout
    return "1080,1920" in out and "audio" in out


status = lambda i: get(i)["Status"]["value"]  # noqa: E731
ready = lambda i: (get(i)["Media status"] or {}).get("value") == "ready"  # noqa: E731
answer = lambda scenes, css=CSS: f"=== CSS ===\n{css}\n" + "\n".join(f"=== SCENE {n} ===\n{s}" for n, s in enumerate(scenes, 1))  # noqa: E731
good = [s["html"] for s in SCENES]
llm.parts = [{"title": s["title"], "text": "", "say": s["say"]} for s in SCENES]

print("1. The AI model designs the video")
evil = [good[0] + '<script>fetch("http://hub/api")</script>', *good[1:]]
cut = [good[0], good[1], good[2], '<h1 style="position:absolute;left:700px;top:500px;white-space:nowrap;font-size:120px">Write them down tonight</h1>']
llm.design = [answer(evil), answer(cut), answer(good)]
one = brief("Night messages", "video")
make()
asked = [c for c in llm.calls if "motion designer" in c["messages"][0]["content"]]
expect("the video is made from its design", ready(one) and "design" not in (get(one)["Media"] or ""), get(one)["Note"])
expect("a script is refused, and the model is told why", len(asked) == 3 and "<script> is not allowed" in asked[1]["messages"][1]["content"], len(asked))
expect("words that are cut off are found in the browser", "outside the safe area" in asked[-1]["messages"][1]["content"], asked[-1]["messages"][1]["content"][-400:])
expect("a real video with sound", keep("model.mp4"))
postiz.files.clear()
llm.design = ["I cannot do that."] * 3
calls = len(llm.calls)
two = brief("Night messages again", "video")
make()
expect("after three bad designs it uses your brand template", ready(two) and len(llm.calls) == calls + 4 and keep("template.mp4"), (get(two)["Note"], len(llm.calls) - calls))
shop(video_design="template")
calls = len(llm.calls)
three = brief("Simple", "video")
make()
expect("you can always choose the template", ready(three) and len(llm.calls) == calls + 1, len(llm.calls) - calls)
expect("the hub writes the captions with the model", drafts() and status(one) == "drafted" and len(postiz.posts) == 6, (0, len(postiz.posts)))

print("2. An AI app writes, without any AI key")
settings = use_env(False)
the_hub.settings.reload()  # the same as removing the key in the app.
shop(writer="app")
postiz.posts.clear(); postiz.files.clear()
calls = len(llm.calls)


def tool(name, **arguments):
    call = urllib.request.Request(f"http://127.0.0.1:{HUB}/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}).encode(),
                                  {"Authorization": "Bearer test-hub-token"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(call, timeout=120) as r:
        out = json.loads(r.read())["result"]
    tool.picture = next((c for c in out["content"] if c["type"] == "image"), None)
    return out["isError"], out["content"][0]["text"]


four, draft, other = brief("Night shop", "video"), brief("Not approved yet", "carousel", "draft"), brief("Reads", "text", slug="test-news")
make()
expect("the idea waits, and says what to tell your AI app", f"Make idea {four} for test-shop" in (get(four)["Note"] or "") and status(four) == "approved", get(four)["Note"])
expect("the drafts wait too", drafts() and status(four) == "approved" and not postiz.posts, 0)
expect("a workspace that uses the model says that the key is missing", status(other) == "error" and "key of your AI model is missing" in get(other)["Note"], get(other)["Note"])
work_list = json.loads(tool("get_work", brand="test-shop")[1])
mine = work_list["ideas"][0]
expect("get_work gives the approved idea first, with its rules", mine["idea"] == str(four) and mine["missing"] == ["video", "captions"] and work_list["brand"]["banned claims"] == "guaranteed sales"
       and {c["channel"] for c in mine["channels"]} == {"instagram", "youtube"}, work_list)
expect("the guide has the brand colours", "#FCA311" in tool("design_guide", brand="test-shop", format="video")[1])
bad, said = tool("preview_design", brand="test-shop", idea=str(four), scenes=[{**SCENES[0], "html": "<iframe></iframe>"}, *SCENES[1:]], css=CSS)
expect("an unsafe page never reaches the browser", bad and "not allowed" in said, said)
bad, said = tool("preview_design", brand="test-shop", idea=str(four), scenes=[{**SCENES[0], "say": "We answer 97 shops."}, *SCENES[1:]], css=CSS)
expect("an invented number is refused", bad and "97" in said, said)
bad, said = tool("preview_design", brand="test-shop", idea=str(four), scenes=SCENES, css=CSS)
picture = base64.b64decode(tool.picture["data"]) if tool.picture else b""
expect("the app gets a picture of its own video", not bad and picture[:2] == b"\xff\xd8" and "No problems" in said, said)
expect("a preview saves nothing", not get(four)["Media"])
hidden = [*SCENES[:3], {**SCENES[3], "html": cut[3]}]
bad, said = tool("save_design", brand="test-shop", idea=str(four), scenes=hidden, css=CSS)
expect("a video with cut off words is not saved", bad and "Not saved" in said and not get(four)["Media"], said)
expect("the wrong brand cannot touch it", tool("save_design", brand="test-news", idea=str(four), scenes=SCENES, css=CSS)[0])
bad, said = tool("save_design", brand="test-shop", idea=str(four), scenes=SCENES, css=CSS)
expect("a good video is saved", not bad and "making it now" in said, said)
make()
expect("the platform makes the video with voice and music", ready(four) and keep("app.mp4"), get(four)["Note"])
expect("it still waits for the captions", drafts() and not postiz.posts and "Waiting for your AI app" in (get(four)["Note"] or ""), get(four)["Note"])
expect("a banned claim in a caption is refused", tool("save_captions", brand="test-shop", idea=str(four), captions=[{"channel": "instagram", "text": "Guaranteed sales!"}, {"channel": "youtube", "text": "Hi"}])[0])
expect("every channel needs its caption", "youtube" in tool("save_captions", brand="test-shop", idea=str(four), captions=[{"channel": "instagram", "text": "Hi"}])[1])
bad, said = tool("save_captions", brand="test-shop", idea=str(four), captions=[{"channel": "instagram", "text": "For Instagram & <friends>"}, {"channel": "youtube", "text": "For YouTube"}])
expect("captions are saved", not bad, said)
expect("then the hub makes the drafts with exactly these words", drafts() and status(four) == "drafted" and len(postiz.posts) == 2
       and any("For Instagram &amp; &lt;friends&gt;" in json.dumps(p) for p in postiz.posts), (0, postiz.posts))
expect("only drafts, never published", {r["type"] for r in postiz.requests} == {"draft"})
expect("a finished idea can no longer change", tool("save_captions", brand="test-shop", idea=str(four), captions=[{"channel": "instagram", "text": "x"}, {"channel": "youtube", "text": "y"}])[0])
slides = [{"title": f"Tip {n}", "text": "Short and clear"} for n in range(1, 6)]
expect("slides are saved for an idea that is not approved yet", not tool("save_slides", brand="test-shop", idea=str(draft), slides=slides)[0] and status(draft) == "draft")
make()
expect("nothing is made until you approve it", not ready(draft))
rows.change("briefs", draft, {"Status": "approved"})
make()
expect("after your yes, the slides are made with the app's words", ready(draft) and len(llm.calls) == calls, (get(draft)["Note"], len(llm.calls) - calls))
expect("no tool can approve or publish", not [t["name"] for t in hub.TOOLS if re.search("approve|publish|send|accept", t["name"])])
print("3. Slides by an AI app, and what it is told")
scenes = [{"title": f"Point {n}", "html": f'<h1 style="position:absolute;left:100px;top:400px;width:800px;font-size:120px">Point {n}</h1>'} for n in range(1, 6)]
five = brief("Designed slides", "carousel", "draft")
expect("slides have their own guide", "1350" in tool("design_guide", brand="test-shop", format="carousel")[1])
bad, said = tool("preview_design", brand="test-shop", idea=str(five), scenes=scenes, css="h1 { font-weight: 800; }")
expect("the app gets a picture of its slides", not bad and tool.picture and "No problems" in said, said)
bad, said = tool("preview_design", brand="test-shop", idea=str(five), scenes=[{**scenes[0], "html": scenes[0]["html"].replace("top:400px", "top:1300px")}, *scenes[1:]], css="h1 { font-weight: 800; }")
expect("a slide that runs off the page is found", "Must be fixed" in said, said)
expect("the design is saved, and made after your yes", not tool("save_design", brand="test-shop", idea=str(five), scenes=scenes, css="h1 { font-weight: 800; }")[0] and not ready(five))
rows.change("briefs", five, {"Status": "approved"})
make()
made = [m["file"] for m in json.loads(get(five)["Media"])] if ready(five) else []
expect("five slides of 1080 x 1350", len(made) == 5 and all((media.folder() / m).read_bytes()[16:24] == (1080).to_bytes(4, "big") + (1350).to_bytes(4, "big") for m in made), get(five)["Note"])
rows.add("briefs", {"Title": "A loud one", "Brand": [ids["test-shop"]], "Angle": "x", "Status": "rejected", "Format": "text", "Why not": "We never shout", "Approved at": store.now()})
note = json.loads(tool("catch_up", brand="test-shop")[1])
expect("catch_up tells what was rejected and why, and what the app did", "We never shout" in json.dumps(note) and any("Designed slides" in line for line in note["what happened"]), note)
expect("another brand's note has none of it", "We never shout" not in tool("catch_up", brand="test-news")[1] and "Designed slides" not in tool("catch_up", brand="test-news")[1])
print(f"\n{passed} passed, {failed} failed", flush=True)
if os.environ.get("STAY"):
    five = brief("Reply before you sleep", "video")
    make()
    print(f"The hub is on http://127.0.0.1:{HUB}/mcp with the token test-hub-token. Idea {five} waits. Stop with Ctrl+C.", flush=True)
    while True:
        time.sleep(5)
        make()
sys.exit(bool(failed))
