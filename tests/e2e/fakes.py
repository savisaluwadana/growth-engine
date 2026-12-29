"""Stand-ins for Postiz and the AI model. They follow Postiz's public API and can be told to fail."""
import json
import re
import threading
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

REQUIRED_SETTINGS = {"instagram": ["post_type"], "x": ["who_can_reply_post"], "youtube": ["title", "type"],
                     "tiktok": ["privacy_level", "duet", "stitch", "comment", "autoAddMusic", "brand_content_toggle",
                                "brand_organic_toggle", "content_posting_method"]}


class Fake:
    def __init__(self, handler):
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.fake = self
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def raw(self):
        return self.rfile.read(int(self.headers["Content-Length"]))

    def body(self):
        return json.loads(self.raw())


class PostizHandler(Handler):
    def ready(self):
        fake = self.server.fake
        if fake.down:
            self.answer(503, {"message": "down"})
        elif self.headers.get("Authorization") != "test-postiz-key":
            self.answer(401, {"msg": "Invalid API key"})
        else:
            return True

    def do_GET(self):
        if not self.ready():
            return
        fake, parts = self.server.fake, urlsplit(self.path)
        if parts.path == "/integrations":
            return self.answer(200, fake.channels)
        if parts.path == "/posts":
            query = parse_qs(parts.query)
            start, end = (datetime.fromisoformat(query[k][0].replace("Z", "+00:00")) for k in ("startDate", "endDate"))
            posts = [p for p in fake.posts if start <= datetime.fromisoformat(p["publishDate"].replace("Z", "+00:00")) <= end]
            return self.answer(200, {"posts": posts, "total": len(posts), "hasMore": False})
        if parts.path.startswith("/analytics/post/"):
            return self.answer(200, fake.analytics.get(parts.path.rsplit("/", 1)[1], []))
        self.answer(404, {})

    def do_POST(self):
        raw = self.raw()
        if not self.ready():
            return
        fake = self.server.fake
        if self.path == "/upload":
            name = re.search(rb'name="file"; filename="([^"]+)"', raw).group(1).decode()
            data = raw.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            fake.files[name] = data
            return self.answer(201, {"id": f"media-{len(fake.files)}", "name": name, "path": f"http://localhost:4007/uploads/2026/12/29/{name}"})
        body = json.loads(raw)
        fake.requests.append(body)
        if fake.refuse:
            return self.answer(400, {"msg": "Please fix your settings"})
        # The same required parts as Postiz's CreatePostDto.
        assert body["type"] in ("draft", "schedule", "now") and isinstance(body["shortLink"], bool)
        assert isinstance(body["tags"], list) and datetime.fromisoformat(body["date"].replace("Z", "+00:00"))
        saved = []
        for post in body["posts"]:
            channel = next((c for c in fake.channels if c["id"] == post["integration"]["id"]), None)
            if not channel:
                return self.answer(400, {"msg": "Integration not found"})
            needed = [n for n in REQUIRED_SETTINGS.get(channel["identifier"], []) if n not in post["settings"]]
            if needed:
                return self.answer(400, {"msg": f"{needed} is required"})
            assert re.sub("<[^>]*>", "", post["value"][0]["content"]).strip()
            assert all(m["id"] == "" and re.fullmatch(r"/2026/12/29/[\w.-]+\.(png|mp4)", m["path"]) for m in post["value"][0]["image"]), post["value"][0]["image"]
            row = {"id": uuid.uuid4().hex, "content": post["value"][0]["content"], "image": post["value"][0]["image"], "publishDate": body["date"],
                   "state": "DRAFT" if body["type"] == "draft" else "QUEUE",
                   "integration": {"id": channel["id"], "providerIdentifier": channel["identifier"]}}
            with fake.lock:
                fake.posts.append(row)
            saved.append({"postId": row["id"], "integration": channel["id"]})
        if fake.lose_answer:
            # Postiz saved the draft, then the connection broke before the answer arrived.
            fake.lose_answer = False
            self.connection.close()
            return
        self.answer(201, saved)


class LlmHandler(Handler):
    def do_POST(self):
        body = self.body()
        self.server.fake.calls.append(body)
        if self.server.fake.reply:
            return self.answer(200, {"choices": [{"message": {"content": self.server.fake.reply}}]})
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if "You test a connection" in system:
            return self.answer(200, {"choices": [{"message": {"content": "ready"}}]})
        if " designer" in system.split("\n")[0][:120]:
            if self.server.fake.design:
                return self.answer(200, {"choices": [{"message": {"content": self.server.fake.design.pop(0)}}]})
            scenes = json.loads(user[:user.rindex("}\n\nYour last answer")] + "}" if "Your last answer" in user else user)["scenes"]
            text = "=== CSS ===\n.w { position: absolute; left: 130px; right: 190px; top: 400px; animation: up .5s both; }\nh1 { font-size: 110px; }\n@keyframes up { from { opacity: 0; } to { opacity: 1; } }\n"
            text += "".join(f"=== SCENE {n} ===\n<div class=\"w\"><h1>{s['title']}</h1></div>\n" for n, s in enumerate(scenes, 1))
            return self.answer(200, {"choices": [{"message": {"content": f"```\n{text}```"}}]})
        if "You write the words for" in system:
            least = int(re.search(r"Give (\d+) to", system).group(1))
            words = self.server.fake.parts or [
                {"title": "Customers message you at midnight", "text": "They ask the price & the size. <b>You are asleep.</b>",
                 "say": "It is midnight, and a customer just asked for a price."},
                {"title": "By morning they bought somewhere else", "text": "A slow answer feels like a no."},
                {"title": "Answer the first question at once", "text": "Price, sizes and delivery cover most messages."},
                {"title": "Hand over when it matters", "text": "A person should still handle problems and special orders."},
                {"title": "Start with your ten most common questions", "text": "Write them down today."}]
            return self.answer(200, {"choices": [{"message": {"content": "Here you go:\n" + json.dumps({"parts": words[:max(least, 1)]})}}]})
        brand = re.search(r'for the brand "([^"]+)"', system).group(1)
        platform = re.search(r"one (\S+) post", system).group(1)
        angle = re.search(r"What to say: (.*)", user).group(1)
        text = f"{brand} on {platform} — {angle} & more.\nSee <today>."
        self.answer(200, {"choices": [{"message": {"content": text}}]})


def postiz(channels):
    fake = Fake(PostizHandler)
    fake.channels, fake.posts, fake.requests, fake.files, fake.analytics = channels, [], [], {}, {}
    fake.down = fake.refuse = fake.lose_answer = False
    return fake


def llm():
    fake = Fake(LlmHandler)
    fake.calls, fake.reply, fake.parts, fake.design = [], None, None, []
    return fake


class ClipsHandler(Handler):
    """OpenShorts: starts a job, is busy once, then has two clips."""

    def do_POST(self):
        fake, body = self.server.fake, self.body()
        if not body.get("acknowledged"):
            return self.answer(400, {"detail": "You must confirm"})
        fake.jobs.append(body)
        self.answer(200, {"job_id": "job-1", "status": "queued"})

    def do_GET(self):
        fake = self.server.fake
        if self.path.startswith("/videos/"):
            self.send_response(200)
            self.send_header("Content-Length", str(len(fake.video)))
            self.end_headers()
            return self.wfile.write(fake.video)
        fake.asked += 1
        done = fake.asked > 1
        self.answer(200, {"status": "completed" if done else "processing", "logs": [], "result": {"clips": [
            {"video_url": f"/videos/job-1/clip_{n}.mp4", "video_title_for_youtube_short": f"Good moment {n}",
             "video_description_for_instagram": f"What happens in moment {n}"} for n in (1, 2)]} if done else None})


def clips(video):
    fake = Fake(ClipsHandler)
    fake.video, fake.jobs, fake.asked = video, [], 0
    return fake


class RouterHandler(Handler):
    """OpenRouter's picture and video services, as in its documentation."""

    def key_ok(self):
        if self.headers.get("Authorization") != "Bearer router-key-123456789":
            self.answer(401, {"error": {"code": 401, "message": "No auth"}})
            return False
        return True

    def do_GET(self):
        fake = self.server.fake
        if self.path == "/other-place/video.mp4":  # a different host would hold the file
            fake.leaked = fake.leaked or bool(self.headers.get("Authorization"))
            self.send_response(200)
            self.end_headers()
            return self.wfile.write(fake.video)
        if not self.key_ok():
            return
        if self.path == "/images/models":
            return self.answer(200, {"data": [{"id": "test/picture", "name": "Test Picture"}]})
        if self.path == "/videos/models":
            return self.answer(200, {"data": [{"id": "test/video", "name": "Test Video", "supported_durations": [4, 8], "supported_aspect_ratios": ["16:9", "9:16"],
                                               "supported_resolutions": ["720p", "1080p"], "generate_audio": True}]})
        if self.path.startswith("/videos/job-1/content"):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/other-place/video.mp4")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if self.path == "/videos/job-1":
            fake.polls += 1
            if fake.polls == 1:
                return self.answer(503, {"error": {"message": "busy"}})
            if fake.polls == 2:
                return self.answer(200, {"id": "job-1", "status": "in_progress"})
            return self.answer(200, {"id": "job-1", "status": "completed", "usage": {"cost": 0.4}, "unsigned_urls": [f"{fake.url}/videos/job-1/content?index=0"]})
        self.answer(404, {})

    def do_POST(self):
        fake, body = self.server.fake, self.body()
        if not self.key_ok():
            return
        fake.paid.append((self.path, body, self.headers.get("Idempotency-Key")))
        if fake.fail:
            return self.answer(*fake.fail)
        if self.path == "/images":
            import base64
            return self.answer(200, {"data": [{"b64_json": base64.b64encode(fake.picture).decode(), "media_type": "image/png"}], "usage": {"cost": 0.04}})
        self.answer(202, {"id": "job-1", "status": "pending", "polling_url": f"{fake.url}/videos/job-1"})


def router(picture, video):
    fake = Fake(RouterHandler)
    fake.picture, fake.video, fake.paid, fake.polls, fake.fail, fake.leaked = picture, video, [], 0, None, False
    return fake


class FalHandler(Handler):
    """An MCP service with the tools that fal documents. It answers as an event stream."""
    TOOLS = [{"name": n, "description": n, "inputSchema": {"type": "object", "properties": p, "required": list(p)}} for n, p in (
        ("run_model", {"endpoint_id": {"type": "string"}, "input": {"type": "object"}}), ("submit_job", {"endpoint_id": {"type": "string"}, "input": {"type": "object"}}),
        ("check_job", {"endpoint_id": {"type": "string"}, "request_id": {"type": "string"}}), ("get_job_result", {"endpoint_id": {"type": "string"}, "request_id": {"type": "string"}}))]

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.server.fake.video if self.path.endswith("mp4") else self.server.fake.picture)

    def do_POST(self):
        fake, message = self.server.fake, self.body()
        if self.headers.get("Authorization") != "Bearer fal-key":
            return self.answer(401, {"error": "bad key"})
        if "id" not in message:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        name, given = message.get("params", {}).get("name"), message.get("params", {}).get("arguments")
        if message["method"] == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fal", "version": "1"}}
        elif message["method"] == "tools/list":
            result = {"tools": self.TOOLS}
        else:
            fake.used.append((name, given))
            data = {"run_model": {"status": "completed", "result": {"images": [{"url": f"{fake.url}/files/one.png", "width": 8}]}},
                    "submit_job": {"request_id": "r-1", "status": "IN_QUEUE", "status_url": "https://queue.fal.run/x/status"},
                    "check_job": {"status": "COMPLETED" if sum(u[0] == "check_job" for u in fake.used) > 1 else "IN_PROGRESS", "response_url": "https://queue.fal.run/x"},
                    "get_job_result": {"video": {"url": f"{fake.url}/files/clip.mp4"}}}[name]
            if fake.evil:
                data = {"status": "completed", "result": {"images": [{"url": fake.evil}]}}
            result = {"content": [{"type": "text", "text": json.dumps(data)}]}
        text = f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'method': 'notifications/progress', 'params': {}})}\n\nevent: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': message['id'], 'result': result})}\n\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", "s1")
        self.end_headers()
        self.wfile.write(text)


def fal(picture, video):
    fake = Fake(FalHandler)
    fake.picture, fake.video, fake.used, fake.evil = picture, video, [], ""
    return fake


class TwentyHandler(Handler):
    """The REST service of Twenty, as in the source of version 2.76.0. It has two workspaces, and each key opens only its own."""
    NAMES = {"people": "Person", "companies": "Company", "opportunities": "Opportunity", "notes": "Note", "noteTargets": "NoteTarget"}

    def place(self):
        fake = self.server.fake
        found = fake.places.get((self.headers.get("Authorization") or "").removeprefix("Bearer "))
        if found is None or fake.locked:
            self.answer(401, {"statusCode": 401, "error": "UnauthorizedException", "messages": ["Token invalid."]})
            return None
        return found

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path == "/healthz":
            return self.answer(200, {"status": "ok"})
        place = self.place()
        if place is None:
            return
        many, _, ident = parts.path.removeprefix("/rest/").partition("/")
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        records = list(place[many].values())
        if ident:
            one = self.NAMES[many]
            return self.answer(200, {"data": {one[0].lower() + one[1:]: place[many].get(ident)}})
        if "filter" in query:
            field, value = re.fullmatch(r'([\w.]+)\[eq\]:"(.*)"', query["filter"]).groups()
            records = [r for r in records if self.dig(r, field) == value]
        ids = [r["id"] for r in records]
        start = ids.index(query["starting_after"]) + 1 if "starting_after" in query else 0
        page = records[start:start + int(query.get("limit", 60))]
        self.answer(200, {"data": {many: page}, "totalCount": len(records), "pageInfo": {"hasNextPage": start + len(page) < len(records), "endCursor": page[-1]["id"] if page else None}})

    @staticmethod
    def dig(record, field):
        for name in field.split("."):
            record = (record or {}).get(name)
        return record

    def do_POST(self):
        body, place = self.body(), self.place()
        if place is None:
            return
        parts = urlsplit(self.path)
        many = parts.path.removeprefix("/rest/")
        email = self.dig(body, "emails.primaryEmail")
        if email and any(self.dig(r, "emails.primaryEmail") == email and r["id"] != body["id"] for r in place[many].values()):
            return self.answer(400, {"messages": ["A duplicate entry was detected"]})
        if many == "opportunities" and body["stage"] not in ("NEW", "SCREENING", "MEETING", "PROPOSAL", "CUSTOMER"):
            return self.answer(400, {"messages": ["Invalid stage"]})
        if body["id"] in place[many] and "upsert=true" not in parts.query:
            return self.answer(400, {"messages": ["A duplicate entry was detected"]})
        place[many][body["id"]] = {**place[many].get(body["id"], {"createdBy": {"source": "API"}}), **body}
        self.server.fake.changes += 1
        self.answer(201, {"data": {f"create{self.NAMES[many]}": place[many][body["id"]]}})

    def do_PATCH(self):
        body, place = self.body(), self.place()
        if place is None:
            return
        many, _, ident = urlsplit(self.path).path.removeprefix("/rest/").partition("/")
        place[many][ident].update(body)
        self.answer(200, {"data": {f"update{self.NAMES[many]}": place[many][ident]}})


def twenty():
    import base64
    fake = Fake(TwentyHandler)
    key = lambda n: "h." + base64.urlsafe_b64encode(json.dumps({"type": "API_KEY", "workspaceId": n}).encode()).decode().rstrip("=") + ".s"  # noqa: E731
    sample = {"id": "sample", "name": "Platform Migration", "stage": "PROPOSAL", "amount": {"amountMicros": 60000000000, "currencyCode": "USD"}, "createdBy": {"source": "SYSTEM"}}
    fake.keys = {n: key(n) for n in ("one", "two")}
    fake.places = {k: {**{m: {} for m in TwentyHandler.NAMES}, "opportunities": {"sample": dict(sample)}} for k in fake.keys.values()}
    fake.locked, fake.changes = False, 0
    return fake
