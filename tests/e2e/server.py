"""Checks what is only used on a rented server: "Start today", the private address, and the Azure setup script with a stand-in for Azure.

    python3 tests/e2e/server.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
work = Path(tempfile.mkdtemp(prefix="growth-server-"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))
import fakes  # noqa: E402
from growth import brands, hub, research  # noqa: E402

passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:1500]}]" if not condition else ""), flush=True)


ADDRESS = "https://growth-engine.tail1.ts.net"
llm = fakes.llm()
llm.reply = "Here are they:\n" + json.dumps([
    {"title": "Answer the first question at once", "angle": "Most buyers ask the price first. Put it in the reply.", "format": "text"},
    {"title": "Guaranteed sales tomorrow", "angle": "We promise it.", "format": "image"},
    {"title": "Three replies to keep ready", "angle": "Price, size and delivery.", "format": "carousel"}])
(work / "env").write_text(f"HUB_TOKEN=nod-key\nDASHBOARD_KEY=my-key\nLLM_API_KEY=k\nLLM_MODEL=m\nLLM_BASE_URL={llm.url}\nON_DEMAND=true\nADDRESS={ADDRESS}\nPOSTIZ_ADDRESS={ADDRESS}:8443\n")
brands.ROOT = work
(work / "brands").mkdir()
for slug, name, active in (("shop", "Shop", True), ("blog", "Blog", True), ("old", "Old", False)):
    brands.write({"slug": slug, "name": name, "audience": "a", "offer": "o", "tone": "t", "postiz_group": name, "active": active, "facts": ["Opened in 2020."],
                  "banned_claims": ["guaranteed sales"], "channels": [], "research": {"sources": ["reddit"], "searches": ["slow replies", "price questions"]}})
searched = []


def fake_research(rows, settings, brand, mock=False, topics=None):
    searched.append((brand["slug"], topics))
    if brand["slug"] == "blog":
        raise research.Problem("last30days could not finish")
    row = next(r for r in rows.list("brands") if r["Slug"] == brand["slug"])
    rows.add("evidence", {"Title": "Nobody answers", "Brand": [row["id"]], "Status": "new", "Key": f"{brand['slug']}|{len(searched)}"})


research.run = fake_research
the_hub = hub.Hub()
rows = the_hub.rows()
server = ThreadingHTTPServer(("127.0.0.1", 0), hub.handler(the_hub))
threading.Thread(target=server.serve_forever, daemon=True).start()
cookie = ""


def call(path, body=None, host=urllib.parse.urlsplit(ADDRESS).netloc, **more):
    request = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", None if body is None else json.dumps(body).encode(),
                                     {"Host": host, "Content-Type": "application/json", "Cookie": cookie, **more})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as r:
            return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}"), error.headers


print("The private address")
expect("another address is refused", call("/api/workspaces", host="evil.example")[0] == 403 and call("/api/workspaces", host="x.tail1.ts.net")[0] == 403)
expect("another website cannot send anything", call("/api/sign-in", {"key": "my-key"}, Origin="https://evil.example")[0] == 403 and call("/api/sign-in", {"key": "my-key"}, Origin="http://growth-engine.tail1.ts.net")[0] == 403)
status, _, headers = call("/api/sign-in", {"key": "my-key"}, Origin=ADDRESS)
expect("you sign in, and the cookie only travels encrypted", status == 200 and "; Secure" in headers["Set-Cookie"] and "HttpOnly" in headers["Set-Cookie"])
cookie = headers["Set-Cookie"].split(";")[0]
seen = call("/api/workspaces")[1]
expect("Postiz opens on its private address", seen["server"] is True and seen["tools"]["posts"] == f"{ADDRESS}:8443", seen["tools"])
expect("it still works on the server itself", call("/api/workspaces", host="localhost:8090")[0] == 200)

print("You are here")
the_hub.machine.here = 0
call("/api/parts")
expect("an open window alone does not keep it on", the_hub.machine.here == 0)
call("/api/parts", **{"X-Here": "1"})
expect("a touch does", time.time() - the_hub.machine.here < 5)
expect("nobody can do this without signing in", (setattr(the_hub.machine, "here", 0), call("/api/parts", **{"X-Here": "1", "Cookie": ""}))[1][0] == 401 and the_hub.machine.here == 0)

print("Start today")
expect("it starts", "Started" in call("/api/day", {"go": True})[1]["message"])
for _ in range(100):
    now = call("/api/day")[1]
    if now["done"]:
        break
    time.sleep(0.1)
expect("every active workspace gets a search and ideas, and one failure does not stop the rest", now["done"] and [s for s, _ in searched] == ["blog", "shop"] and "Shop: 1 new finding and 2 new ideas" in " ".join(now["said"])
       and "the search failed" in " ".join(now["said"]), (now, searched))
ideas = rows.list("briefs")
expect("an idea with a banned claim is dropped, and all others only wait for you", len(ideas) == 4 and {b["Status"]["value"] for b in ideas} == {"draft"} and not any("Guaranteed" in b["Title"] for b in ideas), [b["Title"] for b in ideas])
calls = len(llm.calls)
expect("the brand's own notes and rules are sent, and no other brand's", all("Opened in 2020" in json.dumps(c) for c in llm.calls) and not any("Blog" in json.dumps(c) and "\"Shop\"" in json.dumps(c) for c in llm.calls))
expect("a second time on one day costs nothing", "done" in call("/api/day", {"go": True})[1]["message"] and (time.sleep(0.5), len(llm.calls))[1] == calls)
expect("you can choose a daily time, and only a real one", call("/api/day", {"at": "08:30"})[0] == 200 and call("/api/day", {"at": "8 am"})[0] == 400 and call("/api/day")[1]["at"] == "08:30")

print("The server in your screens")
the_hub.machine.decide({})
about = call("/api/day")[1]["machine"]
expect("it says why it is on", about["why"] and about["limit"] == 4 * 3600, about)
call("/api/machine", {"do": "stay"})
expect("you can keep it on", (the_hub.machine.decide({}), the_hub.machine.why)[1] == "You asked it to stay on")
the_hub.power.queue = {"read": time.time(), "next": time.time() + 900, "waiting": False}
expect("it does not switch off just before a post", call("/api/machine", {"do": "off"})[0] == 400)
the_hub.power.queue = {}
call("/api/machine", {"do": "off"})
the_hub.machine.decide({})
wish = json.loads((work / "state/wanted.json").read_text())["machine"]
expect("you can switch it off, and it plans the next start and copies your data", wish["off"] and time.strftime("%H:%M", time.localtime(wish["wake_at"])) == "08:20" and list((work / "state/backups").glob("*.db")), wish)

print("The Azure setup script, with a stand-in for Azure")
tools = work / "bin"
tools.mkdir()
(tools / "az").write_text(f'''#!{sys.executable}
import json, os, sys
from pathlib import Path
a, home = sys.argv[1:], Path("{work}")
state = home / "vm"
with (home / "az.log").open("a") as f: f.write(json.dumps(a) + "\\n")
text = " ".join(a)
if text.startswith("vm get-instance-view"):
    if not state.exists(): sys.exit(3)
    print(state.read_text())
elif text.startswith("deployment group create"): state.write_text("PowerState/deallocated")
elif text.startswith("vm start"): state.write_text("PowerState/running")
elif text.startswith("policy assignment list"): print((home / "allowed").read_text() if (home / "allowed").exists() else "")
elif text.startswith("vm list-skus"): print({{"centralindia": "Standard_B1s\\nStandard_B2ms", "southeastasia": "Standard_B1s", "koreacentral": "Standard_B2as_v2\\nStandard_D2s_v3"}}.get(a[3], ""))
elif text.startswith("group show"):
    if not (home / "group").exists(): sys.exit(3)
    print((home / "group").read_text())
elif text.startswith("storage account list"): print("growthabc")
elif text.startswith("vm run-command invoke"):
    given = a[a.index("--parameters") + 1:a.index("--query")] if "--parameters" in a else ["key"]
    tries = home / "tries"
    n = int(tries.read_text()) if tries.exists() else 0
    if given[0] == "open": tries.write_text(str(n + 1))
    print("Enable succeeded: \\n[stdout]\\n" + {{"install": "building\\nGE_INSTALLED", "join": "GE_JOIN=https://login.tailscale.com/a/abc",
          "open": ["GE_NOT_JOINED", "GE_HTTPS=https://login.tailscale.com/f/serve?node=x", "GE_ADDRESS=https://growth-engine.tail1.ts.net"][min(n, 2)], "key": "KEY=secret-password"}}[given[0]] + "\\n[stderr]\\n")
elif text.startswith("account show"): print("My credits")
elif text.startswith("rest"): print("https://prod.example/start?sig=1")
elif "show" in a: print("/subscriptions/s/x")
''')
(tools / "az").chmod(0o755)
copy = work / "copy"
subprocess.run(["git", "clone", "-q", str(ROOT), str(copy)], check=True)
subprocess.run(["cp", "-r", str(ROOT / "deploy"), str(copy)], check=True)


def setup(answers, *more):
    done = subprocess.run(["bash", "deploy/azure/setup.sh", *more], cwd=copy, input=answers, capture_output=True, text=True, timeout=60,
                          env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "HOME": str(work)})
    return done.returncode, done.stdout + done.stderr


log = lambda: [json.loads(line) for line in (work / "az.log").read_text().splitlines()]  # noqa: E731
code, said = setup("no\n")
expect("without your yes nothing is made", code == 1 and "Nothing was made" in said and not any(c[:2] in (["group", "create"], ["deployment", "group"]) for c in log()), said)
code, said = setup("yes\n\n\n\n\n")
expect("it goes through all four steps and shows what you need", code == 0 and all(x in said for x in ("https://login.tailscale.com/a/abc", "MagicDNS", "https://growth-engine.tail1.ts.net:8443", "secret-password", "https://prod.example/start?sig=1")), said)
made = next(c for c in log() if c[:3] == ["deployment", "group", "create"])
expect("it uses a region close to you, and only a public key", any("ssh-ed25519" in x for x in made) and any(c[:2] == ["group", "create"] and "centralindia" in c for c in log()), made)
(work / "vm").unlink()
(work / "tries").unlink()
(work / "group").write_text("centralindia")
(work / "allowed").write_text("polandcentral\nKoreaCentral\nsoutheastasia\n")
code, said = setup("delete\nyes\n\n\n\n\n")
last = [c for c in log() if c[:3] == ["deployment", "group", "create"]][-1]
expect("a student subscription gets an allowed region and an available size, after an earlier try elsewhere", code == 0 and "vmSize=Standard_B2as_v2" in last and any(c[:2] == ["group", "create"] and "koreacentral" in c for c in log())
       and any(c[:2] == ["group", "delete"] for c in log()), said)
(work / "allowed").write_text("polandcentral\n")
(work / "vm").unlink()
code, said = setup("yes\n")
expect("when nothing fits, it says so and makes nothing", code == 1 and "No fitting server" in said, said)
(work / "az.log").write_text(json.dumps(last) + "\n")
(work / "vm").write_text("PowerState/deallocated")
code, said = setup("", "update")
expect("an update wakes the server, sends the code, and makes nothing new", code == 0 and "newest code" in said and sum(c[:3] == ["deployment", "group", "create"] for c in log()) == 1, said)
expect("removing needs the word delete", setup("yes\n", "remove")[0] == 1 and not any(c[:2] == ["group", "delete"] for c in log()) and setup("delete\n", "remove")[0] == 0)
print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
