"""Stand-ins for Postiz and the AI model. They follow Postiz's public API and can be told to fail."""
import json
import re
import threading
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

REQUIRED_SETTINGS = {"instagram": "post_type", "x": "who_can_reply_post"}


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

    def body(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))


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
        self.answer(404, {})

    def do_POST(self):
        body = self.body()
        if not self.ready():
            return
        fake = self.server.fake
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
            needed = REQUIRED_SETTINGS.get(channel["identifier"])
            if needed and needed not in post["settings"]:
                return self.answer(400, {"msg": f"{needed} is required"})
            assert re.sub("<[^>]*>", "", post["value"][0]["content"]).strip() and post["value"][0]["image"] == []
            row = {"id": uuid.uuid4().hex, "content": post["value"][0]["content"], "publishDate": body["date"],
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
        brand = re.search(r'for the brand "([^"]+)"', system).group(1)
        platform = re.search(r"one (\S+) post", system).group(1)
        angle = re.search(r"What to say: (.*)", user).group(1)
        text = f"{brand} on {platform} — {angle} & more.\nSee <today>."
        self.answer(200, {"choices": [{"message": {"content": text}}]})


def postiz(channels):
    fake = Fake(PostizHandler)
    fake.channels, fake.posts, fake.requests = channels, [], []
    fake.down = fake.refuse = fake.lose_answer = False
    return fake


def llm():
    fake = Fake(LlmHandler)
    fake.calls, fake.reply = [], None
    return fake
