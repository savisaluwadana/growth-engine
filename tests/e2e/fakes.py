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
            return self.answer(201, {"id": f"media-{len(fake.files)}", "name": name, "path": f"http://localhost:4007/uploads/{name}"})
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
            assert all(set(m) == {"id", "path"} and m["path"].endswith((".png", ".mp4")) for m in post["value"][0]["image"])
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
    fake.calls, fake.reply, fake.parts = [], None, None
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
