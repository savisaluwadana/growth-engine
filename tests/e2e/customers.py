"""Checks Twenty without anything else. Twenty is a stand-in that follows its source code.

    python3 tests/e2e/customers.py
"""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
work = Path(tempfile.mkdtemp(prefix="growth-crm-"))
os.environ.update(GE_ENV_FILE=str(work / "env"), GE_STATE_DIR=str(work / "state"), GE_DATA=str(work / "data"))
import fakes  # noqa: E402
from growth import brands, crm, hub, sales, store  # noqa: E402
from growth.config import Problem, Settings  # noqa: E402

passed = failed = 0


def expect(name, condition, detail=""):
    global passed, failed
    passed, failed = passed + bool(condition), failed + (not condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{str(detail)[:700]}]" if not condition else ""), flush=True)


twenty = fakes.twenty()
os.environ["GE_TWENTY_URL"] = twenty.url
(work / "env").write_text(f"HUB_TOKEN=hub-key\nDASHBOARD_KEY=my-key\n")
settings = Settings()
rows = store.Rows()
brands.ROOT = work
(work / "brands").mkdir()
for slug, name in (("shop", "Test Shop"), ("news", "Test News")):
    brands.write({"slug": slug, "name": name, "audience": "a", "offer": "o", "tone": "t", "postiz_group": name, "active": True, "facts": [], "banned_claims": []})
brands.sync(rows, brands.load())
the_hub = hub.Hub()
the_hub._tools = hub.Tools(settings, rows)
server = ThreadingHTTPServer(("127.0.0.1", 0), hub.handler(the_hub))
threading.Thread(target=server.serve_forever, daemon=True).start()
PORT, cookie = server.server_port, ""
one, two = (twenty.places[twenty.keys[k]] for k in ("one", "two"))


def call(path, body=None, raw=False):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", None if body is None else json.dumps(body).encode(), {"Host": f"localhost:{PORT}", "Content-Type": "application/json", "Cookie": cookie})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as r:
            return (r.status, r.headers) if raw else (r.status, json.loads(r.read()))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def event(ident, kind="person.created", slug="shop", **data):
    person = {"id": ident, "name": "Nimal Perera", "company": "Lotus Shop", "email": f"{ident}@lotus.example", "stage": "contacted", **data.pop("person", {})}
    sales.receive(rows, slug, {"type": kind, "data": {"person": person, **data}})


lead = lambda ident, slug="shop": next(r for r in rows.list("leads") if r["Key"] == f"{slug}|{ident}")  # noqa: E731
sync = lambda: crm.sync(settings, rows, say=lambda *_: None)  # noqa: E731
real = lambda place: [d for d in place["opportunities"].values() if d["id"] != "sample"]  # noqa: E731
cookie = call("/api/sign-in", {"key": "my-key"}, raw=True)[1]["Set-Cookie"].split(";")[0]

print("Off by default")
event("p1")
the_hub.customers()
expect("nothing goes to Twenty while it is off", twenty.changes == 0 and lead("p1")["Name"] == "Nimal Perera")
expect("the page says it is off, and the menu does not show it", call("/api/connections")[1]["crm"] == {"on": False, "linked": []} and not call("/api/workspaces")[1]["tools"]["crm"])
expect("a key is refused until you switch it on", call("/api/crm-key/shop", {"key": twenty.keys["one"]})[0] == 400)

print("Connecting")
call("/api/part/crm", {"mode": "auto"})
expect("a wrong key is refused", call("/api/crm-key/shop", {"key": "abc"})[0] == 400 and call("/api/crm-key/shop", {"key": twenty.keys["one"][:-1] + "x"})[0] == 400 and not crm.keys())
expect("the right key works", call("/api/crm-key/shop", {"key": twenty.keys["one"]})[0] == 200)
status, said = call("/api/crm-key/news", {"key": twenty.keys["one"]})
expect("two ventures cannot use one workspace", status == 400 and "shop" in said["error"], said)
call("/api/crm-key/news", {"key": twenty.keys["two"]})
expect("the page never gets a key back", twenty.keys["one"] not in json.dumps(call("/api/connections")[1]) and call("/api/connections")[1]["crm"]["linked"] == ["shop", "news"])

print("People and deals")
sync()
person = next(iter(one["people"].values()), {})
expect("the person and the company are in Twenty", person.get("name") == {"firstName": "Nimal", "lastName": "Perera"} and one["companies"][person["companyId"]]["name"] == "Lotus Shop", person)
expect("nobody lands in the other venture", not two["people"] and not two["companies"])
expect("somebody who did not answer is no deal", not real(one))
expect("the email address is then only in Twenty", lead("p1")["Email"] == "" and lead("p1")["CRM ID"] == person["id"])
before = twenty.changes
sync()
expect("a second run changes nothing", twenty.changes == before)
event("p1", "reply.received", text="What does it cost?", intent="question", needs_you=True)
sync()
expect("a reply becomes a note on the person", [n["bodyV2"]["markdown"] for n in one["notes"].values()] == ["What does it cost?"] and next(iter(one["noteTargets"].values()))["targetPersonId"] == person["id"])
expect("interest becomes one deal", [d["stage"] for d in real(one)] == ["NEW"])
event("p1", "meeting.booked", meeting={"starts_at": "2027-01-04T10:00:00Z"})
sync()
expect("a meeting moves the deal forward", [d["stage"] for d in real(one)] == ["MEETING"] and lead("p1")["Stage"] == "Meeting", lead("p1"))

print("Twenty wins")
real(one)[0].update(stage="PROPOSAL", amount={"amountMicros": 45000000000, "currencyCode": "LKR"})
person["name"] = {"firstName": "Nimal", "lastName": "de Silva"}
event("p1", "meeting.booked", meeting={"starts_at": "2027-01-06T10:00:00Z"}, person={"stage": "won"})
sync()
expect("a stage that you chose is never pushed back", real(one)[0]["stage"] == "PROPOSAL" and lead("p1")["Stage"] == "Proposal")
expect("a name that you changed stays", person["name"]["lastName"] == "de Silva" and len(one["people"]) == 1)
found = call("/api/workspace/shop")[1]["deals"]
expect("the dashboard shows your deal with its amount, without Twenty's sample deals", [(d["stage"], d["amount"], d["currency"]) for d in found] == [("Proposal", 45000.0, "LKR")], found)
one["people"]["by-hand"] = {"id": "by-hand", "name": {"firstName": "Asha", "lastName": "R"}, "emails": {"primaryEmail": "p2@lotus.example"}}
event("p2", person={"name": "asha"})
sync()
expect("somebody you added by hand is found, not doubled", len(one["people"]) == 2 and one["people"]["by-hand"]["name"]["firstName"] == "Asha" and lead("p2")["CRM ID"] == "by-hand")
expect("the same company is not made twice", len(one["companies"]) == 1)

print("Needs")
idea = lambda form, **more: rows.add("briefs", {"Title": f"A {form}", "Brand": [next(r["id"] for r in rows.list("brands") if r["Slug"] == "news")], "Angle": "x", "Status": "approved", "Format": form, **more})["id"]  # noqa: E731
words = idea("text")
expect("nothing wakes for a text while its captions are written", not {"posting", "makers"} & set(the_hub.needs()))
rows.change("briefs", words, {"Words ready": True})
expect("with its captions, a text needs only Postiz", "posting" in the_hub.needs() and "makers" not in the_hub.needs())
rows.change("briefs", words, {"Status": "drafted"})
film = idea("video")
the_hub.power.choose("makers", "off")
expect("a video while the maker is off says so, and does not wait for ever", not the_hub.needs().get("makers") and next(r for r in rows.list("briefs") if r["id"] == film)["Note"].startswith("Pictures and videos is switched off"))
the_hub.power.choose("makers", "auto")
rows.change("briefs", film, {"Status": "approved"})
expect("switched on, it wakes the maker", "makers" in the_hub.needs())
rows.change("briefs", film, {"Status": "drafted"})

print("Trouble")
event("p3", person={"name": "Kamal", "company": "Third"})
row = lead("p3")
crm.give(crm.Twenty(settings, twenty.keys["one"]), "shop", row)  # the hub stops before it saves the link
sync()
expect("a crash halfway makes no second person", sum(p["name"]["firstName"] == "Kamal" for p in one["people"].values()) == 1)
for n in range(130):
    one["opportunities"][f"d{n}"] = {"id": f"d{n}", "name": f"Deal {n}", "stage": "NEW", "createdBy": {"source": "MANUAL"}}
sync()
expect("more than one page of deals is read", len(crm.deals("shop")) == 131, len(crm.deals("shop")))
event("p4", slug="news")
del twenty.places[twenty.keys["one"]]
try:
    sync()
    said = ""
except Problem as error:
    said = str(error)
expect("a broken key says so, and the other venture still works", "shop" in said and "key" in said and len(two["people"]) == 1, said)
ask = urllib.request.Request(f"http://127.0.0.1:{PORT}/mcp", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_deals", "arguments": {"brand": "shop"}}}).encode(), {"Authorization": "Bearer hub-key"})
with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(ask) as r:
    answer = json.loads(r.read())["result"]
expect("AI apps can read the deals, and no tool can change them", "Proposal" in answer["content"][0]["text"] and not [t["name"] for t in hub.TOOLS if "deal" in t["name"] and t["name"] != "list_deals"])
call("/api/crm-off/shop", {})
expect("disconnecting removes nothing from Twenty", "shop" not in crm.keys() and call("/api/workspace/shop")[1]["deals"] is None and len(one["people"]) == 3)
print(f"\n{passed} passed, {failed} failed")
sys.exit(bool(failed))
