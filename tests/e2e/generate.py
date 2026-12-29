"""Checks AI pictures and videos with the real Baserow, Open Carrusel and HyperFrames. OpenRouter and fal are stand-ins that follow
their documentation, so nothing costs money.

    GE_BASEROW_URL=... GE_CAROUSEL_URL=... GE_RENDER_URL=... python3 tests/e2e/generate.py

MCP_SERVER_URL can point to any MCP server with a "make_picture" tool that has a prompt field, to test with a real one.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
if not all(os.environ.get(k) for k in ("GE_BASEROW_URL", "GE_CAROUSEL_URL", "GE_RENDER_URL")):
    sys.exit(__doc__)
work = Path(tempfile.mkdtemp(prefix="growth-gen-"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"))
import fakes  # noqa: E402
from growth import baserow, brands, generate, mcp, media  # noqa: E402
from growth.config import Problem, Settings, save_state  # noqa: E402

passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:700]}]" if not condition else ""), flush=True)


def refused(action, words):
    try:
        action()
    except Problem as error:
        return words.lower() in str(error).lower() or print("   ", error)
    return False


def ffmpeg(*arguments, name):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *arguments, str(work / name)], check=True)
    return (work / name).read_bytes()


picture = Path(os.environ["SAMPLE_PICTURE"]).read_bytes() if os.environ.get("SAMPLE_PICTURE") else \
    ffmpeg("-f", "lavfi", "-i", "gradients=s=1024x1280:c0=0x0b3954:c1=0xff9f1c:c2=0x2ec4b6:n=3:d=1", "-frames:v", "1", name="p.png")
clip = ffmpeg("-f", "lavfi", "-i", "gradients=s=1280x720:c0=0x0b3954:c1=0xff9f1c:n=2:d=4:speed=0.05", "-t", "4", "-pix_fmt", "yuv420p", name="c.mp4")
postiz = fakes.postiz([])
llm, router, fal = fakes.llm(), fakes.router(picture, clip), fakes.fal(picture, clip)
plain_answer = fakes.LlmHandler.do_POST


def with_pictures(self):
    """The stand-in AI also describes pictures."""
    raw = self.raw()
    body = json.loads(raw)
    if "art director" in body["messages"][0]["content"]:
        self.server.fake.calls.append(body)
        parts = json.loads(body["messages"][1]["content"])["parts"]
        return self.answer(200, {"choices": [{"message": {"content": json.dumps({"pictures": [f"Calm scene {n}" for n, _ in enumerate(parts)]})}}]})
    self.raw = lambda: raw
    plain_answer(self)


fakes.LlmHandler.do_POST = with_pictures
os.environ.update(GE_POSTIZ_URL=postiz.url, GE_OPENROUTER_URL=router.url)
(work / "env").write_text(f"BASEROW_EMAIL=gen-{os.getpid()}@example.com\nBASEROW_PASSWORD=gen-password-123\nPOSTIZ_API_KEY=test-postiz-key\nLLM_API_KEY=k\nLLM_MODEL=m\nLLM_BASE_URL={llm.url}\n")
settings = Settings()
state = baserow.Admin(settings).set_up()
save_state(state)
rows = baserow.Rows(settings, state)
LOOK = {"background": "#14213D", "accent": "#FCA311"}
BRANDS = [{"slug": "shop", "name": "Test Shop", "audience": "a", "offer": "o", "tone": "t", "postiz_group": "S", "look": LOOK, "ai": {"monthly_limit": 1},
           "sound": {"voice": "none", "music": "calm"}},
          {"slug": "news", "name": "Test News", "audience": "a", "offer": "o", "tone": "t", "postiz_group": "N", "ai": {"monthly_limit": 0}}]
brands.sync(rows, BRANDS)
files, ids = {b["slug"]: b for b in BRANDS}, {r["Slug"]: r["id"] for r in rows.list("brands")}


def brief(title, form, visuals, slug="shop"):
    return rows.add("briefs", {"Title": title, "Brand": [ids[slug]], "Angle": "Night messages", "Status": "approved", "Format": form, "Visuals": visuals})["id"]


get = lambda i: next(r for r in rows.list("briefs") if r["id"] == i)  # noqa: E731
make = lambda: media.run(settings, rows, files, say=lambda t: print("   ", t[:260]))  # noqa: E731
ready = lambda i: (get(i)["Media status"] or {}).get("value") == "ready"  # noqa: E731

print("Connections")
expect("without a key nothing is asked", refused(lambda: generate.models(settings, "picture"), "add your openrouter key"))
generate.save({**generate.load(), "key": "router-key-123456789"})
expect("OpenRouter's models are listed", [m["id"] for m in generate.models(settings, "picture")] == ["test/picture"])
expect("the file with the keys is private", (work / "state/connections.json").stat().st_mode & 0o077 == 0)
expect("a wrong MCP key is refused and not saved", refused(lambda: generate.add_connection("fal", f"{fal.url}/mcp", "bearer", "x"), "did not accept the key") and generate.load()["mcp"] == [])
expect("an unprotected address on the internet is refused", refused(lambda: mcp.checked("http://1.1.1.1/mcp"), "https"))
f = generate.add_connection("fal", f"{fal.url}/mcp", "bearer", "fal-key")
offered = {t["name"]: t["arguments"] for t in generate.tools(f, "picture")}
expect("an MCP service connects, and its tools are listed", offered["run_model"] == {"endpoint_id": "", "input": {"prompt": "{prompt}"}}, offered)
expect("the model name must be filled in", refused(lambda: generate.choose("picture", {"kind": "mcp", "connection": f, "tool": "run_model", "arguments": offered["run_model"]}), "endpoint_id"))

print("Pictures from OpenRouter")
one = brief("No choice yet", "carousel", "pictures")
make()
expect("it says what to do when nothing is chosen", "Connections" in get(one)["Note"] and not router.paid, get(one)["Note"])
generate.choose("picture", {"kind": "openrouter", "model": "test/picture"})
rows.change("briefs", one, {"Status": "approved"})
make()
expect("the carousel is made with four paid pictures", ready(one) and len(router.paid) == 4 and router.paid[0][1]["aspect_ratio"] == "4:5", (get(one)["Note"], len(router.paid)))
expect("the picture request asks for no words or logos", "No text" in router.paid[0][1]["prompt"])
expect("the cost is written down for this workspace only", generate.spent(rows, ids["shop"])["cost"] == 0.16 and generate.spent(rows, ids["news"])["cost"] == 0, generate.spent(rows, ids["shop"]))
if os.environ.get("KEEP"):
    for name, data in postiz.files.items():
        (Path(os.environ["KEEP"]) / f"ai-{name}").write_bytes(data)
paid = len(router.paid)
two = brief("Free", "carousel", "design")
make()
expect("the brand design stays free", ready(two) and len(router.paid) == paid)

print("Money")
router.fail = (500, {"error": {"message": "broken"}})
three = brief("Broken", "image", "pictures")
make(); make(); make()
expect("a failed paid request is never repeated by itself", len(router.paid) == paid + 1 and get(three)["Status"]["value"] == "error" and "not tried again" in get(three)["Note"], (len(router.paid), get(three)["Note"]))
router.fail = (402, {"error": {"message": "no credit"}})
rows.change("briefs", three, {"Status": "approved"})
make()
expect("empty credit is explained", "credit is used up" in get(three)["Note"], get(three)["Note"])
router.fail, paid = None, len(router.paid)
os.environ["GE_CAROUSEL_URL"], right = "http://127.0.0.1:9", os.environ["GE_CAROUSEL_URL"]
rows.change("briefs", three, {"Status": "approved"})
media.run(Settings(), rows, files, say=lambda t: None); media.run(Settings(), rows, files, say=lambda t: None)
os.environ["GE_CAROUSEL_URL"] = right
make()
expect("a picture you paid for is kept when a later step fails", ready(three) and len(router.paid) == paid + 1, (len(router.paid) - paid, get(three)["Note"]))
off = brief("Off", "image", "pictures", "news")
make()
expect("a limit of 0 switches it off", "switched off" in get(off)["Note"] and len(router.paid) == paid + 1, get(off)["Note"])
rows.add("spending", {"Title": "x", "Brand": [ids["shop"]], "Cost": "0.9", "When": rows.list("spending")[0]["When"]})
full = brief("Full", "image", "pictures")
make()
expect("the monthly limit stops it before it costs anything", "monthly limit" in get(full)["Note"] and len(router.paid) == paid + 1, get(full)["Note"])
files["shop"]["ai"]["monthly_limit"] = 50

print("Videos from OpenRouter")
generate.choose("video", {"kind": "openrouter", "model": "test/video"})
postiz.files.clear()
film = brief("Moving", "video", "clip")
make()
expect("the video job is started once and waited for", (get(film)["Note"] or "").startswith("The AI video is being made") and router.paid[-1][0] == "/videos", get(film)["Note"])
asked = router.paid[-1][1]
expect("it asks for 9:16, a length the model has, and no sound", (asked["aspect_ratio"], asked["duration"], asked["generate_audio"]) == ("9:16", 8, False) and router.paid[-1][2], asked)
make(); make(); make()
expect("a short outage does not start a second paid job", ready(film) and sum(p[0] == "/videos" for p in router.paid) == 1, (get(film)["Note"], router.polls))
expect("your key is not sent to the place where the file is", router.leaked is False)
result = next(iter(postiz.files.values()), b"")
(work / "v.mp4").write_bytes(result)
size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(work / "v.mp4")], capture_output=True, text=True).stdout.strip()
expect("the finished video is 1080 x 1920", size == "1080,1920", size)
if os.environ.get("KEEP"):
    (Path(os.environ["KEEP"]) / "ai-clip.mp4").write_bytes(result)

print("MCP services")
generate.choose("picture", {"kind": "mcp", "connection": f, "tool": "run_model", "arguments": {"endpoint_id": "fal-ai/test", "input": {"prompt": "{prompt}", "ratio": "{ratio}"}}})
postiz.files.clear()
scenes = brief("By MCP", "video", "pictures")
make()
expect("a video gets its pictures from the MCP service", ready(scenes) and fal.used[0][1]["input"]["ratio"] == "9:16" and "Calm scene" in fal.used[0][1]["input"]["prompt"], (get(scenes)["Note"], fal.used[:1]))
if os.environ.get("KEEP"):
    (Path(os.environ["KEEP"]) / "ai-scenes.mp4").write_bytes(next(iter(postiz.files.values()), b""))
expect("a service without prices is still counted", generate.spent(rows, ids["shop"])["unpriced"] >= 3, generate.spent(rows, ids["shop"]))
generate.choose("video", {"kind": "mcp", "connection": f, "tool": "submit_job", "arguments": {"endpoint_id": "fal-ai/video", "input": {"prompt": "{prompt}", "duration": "{seconds}"}}})
fal.used.clear()
slow = brief("Slow MCP", "video", "clip")
make(); make(); make()
names = [u[0] for u in fal.used]
expect("a slow MCP job is started once and asked again later", ready(slow) and names == ["submit_job", "check_job", "check_job", "get_job_result"] and fal.used[0][1]["input"]["duration"] == 6, (names, get(slow)["Note"]))
fal.evil = f"{os.environ['GE_BASEROW_URL']}/api/_health/"
expect("a service cannot make the hub open your private addresses", refused(lambda: generate.picture(settings, "a test", "4:5"), "returned no picture"))
fal.evil = ""
if os.environ.get("MCP_SERVER_URL"):
    real = generate.add_connection("Official", os.environ["MCP_SERVER_URL"], "none", "")
    tool = next(t for t in generate.tools(real, "picture") if t["name"] == "make_picture")
    generate.choose("picture", {"kind": "mcp", "connection": real, "tool": "make_picture", "arguments": tool["arguments"]})
    data, cost, service = generate.picture(settings, "a small shop", "4:5")
    expect("a server made with the official MCP library works", generate.ending(data) in ("png", "jpg", "webp") and cost is None, service)
generate.remove_connection(f)
expect("removing a connection also stops using it", "video" not in generate.load()["use"])
print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
