"""Your own screens: one workspace per brand.

This is the only place in the hub that can approve things, so it has its own key. Nod's key does not work here.
"""
import base64
import hashlib
import hmac
import json
import re
import threading
import time
from http.cookies import CookieError, SimpleCookie
from urllib.parse import unquote, urlsplit

from . import ai, analytics, brands, crm, generate, mcp, media, posts, power, research, store
from .config import ROOT, STATE_DIR, Problem
from .http import HttpError, request, send

WEB = ROOT / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/app.css": ("app.css", "text/css"),
         "/icons.js": ("icons.js", "text/javascript"), "/geist.woff2": ("geist.woff2", "font/woff2")}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'; "
          "img-src 'self' data:; media-src 'self'; "
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
DAYS = 30
EDITABLE = {"name", "audience", "offer", "tone", "language", "postiz_group", "active", "facts", "banned_claims", "channels", "research",
            "look", "sound", "ai", "sales"}


def picked(row, field):
    return (row.get(field) or {}).get("value") or ""


def files_of(brief):
    """The finished pictures or videos of a brief."""
    try:
        found = json.loads(brief["Media"] or "[]")
    except ValueError:
        return []
    return [{"path": f"/media/{m['file']}", "video": m["file"].endswith(".mp4")} for m in found if isinstance(m, dict) and m.get("file")] if isinstance(found, list) else []


def by_app(brief):
    """True when Claude Code, Codex or another connected app made the words or the video."""
    try:
        return json.loads(brief["Media"] or "{}").get("by") == "app"
    except (ValueError, AttributeError):
        return False


class Dashboard:
    def __init__(self, hub):
        self.hub, self.lock, self.tries = hub, threading.Lock(), []
        hub.counted = (0, None)

    # ---- Signing in ----

    def key(self):
        return self.hub.settings.need("DASHBOARD_KEY", 'Run "python3 ge.py init" to add it, then restart the hub.')

    def ticket(self, until):
        return f"{until}." + hmac.new(self.key().encode(), f"dashboard:{until}".encode(), hashlib.sha256).hexdigest()

    def signed_in(self, handler):
        try:
            cookie = SimpleCookie(handler.headers.get("Cookie") or "").get("growth-session")
        except CookieError:
            return False
        until = (cookie.value if cookie else "").split(".")[0]
        return until.isdigit() and int(until) > time.time() and hmac.compare_digest(cookie.value, self.ticket(until))

    def local(self, handler):
        """Stops other websites from reaching this through your browser."""
        host = handler.headers.get("Host") or ""
        origin = handler.headers.get("Origin")
        here = self.address()
        if here and host == urlsplit(here).netloc:
            return origin in (None, here)
        return urlsplit(f"//{host}").hostname in ("localhost", "127.0.0.1") and origin in (None, f"http://{host}")

    def address(self):
        """Your private https address when this runs on a server, such as https://growth-engine.example.ts.net"""
        return self.hub.settings.get("ADDRESS").rstrip("/")

    def sign_in(self, handler, given):
        with self.lock:
            self.tries = [t for t in self.tries if t > time.time() - 60]
            if len(self.tries) >= 10:
                return self.answer(handler, 429, {"error": "Too many tries. Wait a minute."})
            if not hmac.compare_digest(str(given.get("key", "")).strip().encode(), self.key().encode()):
                self.tries.append(time.time())
                return self.answer(handler, 401, {"error": "That key is not right. Copy DASHBOARD_KEY from your .env file."})
        ticket = self.ticket(int(time.time()) + DAYS * 86400)
        self.answer(handler, 200, {"ok": True}, {
            "Set-Cookie": f"growth-session={ticket}; Path=/; HttpOnly; SameSite=Strict; Max-Age={DAYS * 86400}" + ("; Secure" if self.address() and handler.headers.get("Host") == urlsplit(self.address()).netloc else "")})

    # ---- Requests ----

    def answer(self, handler, status, body, headers=(), kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        handler.send_response(status)
        for name, value in {"Content-Type": kind if kind.startswith(("font", "image", "video")) else f"{kind}; charset=utf-8", "Content-Length": str(len(data)), "Cache-Control": "no-store",
                            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                            "Content-Security-Policy": POLICY, **dict(headers)}.items():
            handler.send_header(name, value)
        handler.end_headers()
        handler.wfile.write(data)

    def get(self, handler):
        path = urlsplit(handler.path).path
        if not self.local(handler):
            return self.answer(handler, 403, {"error": "Open this on your own computer."})
        if path in FILES:
            name, kind = FILES[path]
            return self.answer(handler, 200, (WEB / name).read_bytes(), kind=kind)
        if path.startswith("/media/"):
            return self.file_of(handler, path.removeprefix("/media/"))
        self.run(handler, path, None)

    def file_of(self, handler, name):
        """A finished picture or video. Browsers ask for a video in pieces."""
        if not self.signed_in(handler):
            return self.answer(handler, 401, {"error": "Please sign in."})
        path = media.folder() / name
        if not re.fullmatch(r"[a-z0-9-]+\.(png|mp4)", name) or not path.is_file():
            return self.answer(handler, 404, {"error": "This file is not there anymore."})
        size, kind = path.stat().st_size, "video/mp4" if name.endswith(".mp4") else "image/png"
        wanted = re.fullmatch(r"bytes=(\d+)-(\d*)", handler.headers.get("Range") or "")
        first, last = (int(wanted[1]), min(int(wanted[2] or size - 1), size - 1)) if wanted else (0, size - 1)
        if first > last:
            return self.answer(handler, 416, {"error": "Wrong piece."})
        with path.open("rb") as file:
            file.seek(first)
            data = file.read(last - first + 1)
        self.answer(handler, 206 if wanted else 200, data, {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=604800, immutable",
                    **({"Content-Range": f"bytes {first}-{last}/{size}"} if wanted else {})}, kind)
    def post(self, handler, body):
        if not self.local(handler) or "application/json" not in (handler.headers.get("Content-Type") or ""):
            return self.answer(handler, 403, {"error": "This request is not allowed."})
        try:
            given = json.loads(body)
            assert isinstance(given, dict)
        except (ValueError, AssertionError):
            return self.answer(handler, 400, {"error": "Wrong format."})
        try:
            if handler.path == "/api/sign-in":
                return self.sign_in(handler, given)
        except Problem as error:
            return self.answer(handler, 400, {"error": str(error)})
        self.run(handler, urlsplit(handler.path).path, given)

    def run(self, handler, path, given):
        try:
            if not self.signed_in(handler):
                return self.answer(handler, 401, {"error": "Please sign in."})
            if handler.headers.get("X-Here") == "1":  # you touched the screen a moment ago. An open window alone does not count.
                self.hub.machine.here = time.time()
            parts = [unquote(p) for p in path.strip("/").split("/")][1:]
            action = getattr(self, ("do_" if given is not None else "see_") + (parts[0].replace("-", "_") if parts else ""), None)
            if not path.startswith("/api/") or not action or len(parts) > 2:
                return self.answer(handler, 404, {"error": "Nothing here."})
            arguments = parts[1:] + ([given] if given is not None else [])
            if len(arguments) != action.__code__.co_argcount - 1:
                return self.answer(handler, 404, {"error": "Nothing here."})
            self.answer(handler, 200, action(*arguments))
        except Problem as error:
            self.answer(handler, 400, {"error": str(error)})
        except (HttpError, OSError) as error:
            self.answer(handler, 503, {"error": f"A part of the platform did not answer. {str(error)[:300]}"})

    # ---- Reading ----

    @property
    def rows(self):
        return self.hub.rows()

    def file(self, slug):
        found = next((b for b in brands.load() if b["slug"] == slug), None)
        if not found:
            raise Problem("This workspace does not exist.")
        return found

    def see_workspaces(self):
        tables = {t: self.rows.list(t) for t in ("briefs", "evidence", "leads")}
        ids = {r["Slug"]: r["id"] for r in self.rows.list("brands")}
        out = []
        for file in brands.load():
            mine = {t: [r for r in rows if [b["id"] for b in r["Brand"]] == [ids.get(file["slug"])]] for t, rows in tables.items()}
            waiting = sum(picked(r, "Status") in ("draft", "error") for r in mine["briefs"]) + sum(r["Needs you"] for r in mine["leads"])
            out.append({"slug": file["slug"], "name": file["name"], "active": file.get("active", True),
                        "look": {**brands.LOOK, **file.get("look", {})}, "waiting": waiting,
                        "new_findings": sum(picked(r, "Status") == "new" for r in mine["evidence"])})
        ports = STATE_DIR / "ports.json"
        return {"server": bool(self.address()), "workspaces": out, "sales": json.loads(ports.read_text()) if ports.exists() else {}, "tools": {
            "posts": self.hub.settings.get("POSTIZ_ADDRESS") or f"http://localhost:{self.hub.settings.get('POSTIZ_PORT', '4007')}",
            "steps": f"http://localhost:{self.hub.settings.get('N8N_PORT', '5678')}" if self.hub.power.mode("n8n") != "off" else "",
            "crm": (self.hub.settings.get("TWENTY_ADDRESS") or f"http://localhost:{self.hub.settings.get('TWENTY_PORT', '3020')}") if self.hub.power.mode("crm") != "off" else ""}}

    def see_workspace(self, slug):
        self.file(slug)
        of = lambda table: self.hub.tools().of(table, slug)  # noqa: E731
        posts = of("content")
        channel = lambda r: (r["Channel"][0]["value"].split(":")[-1] if r["Channel"] else "")  # noqa: E731
        latest = {}
        for r in sorted(of("results"), key=lambda r: r["Measured on"] or ""):
            latest[r["Content"][0]["id"] if r["Content"] else r["id"]] = r
        captions = {p["id"]: p for p in posts}
        return {
            "briefs": [{"id": r["id"], "title": r["Title"], "angle": r["Angle"] or "", "offer": r["Offer"] or "", "status": picked(r, "Status"),
                        "format": picked(r, "Format") or "text", "visuals": picked(r, "Visuals") or "design", "note": r["Note"] or "", "source_video": r["Source video"] or "",
                        "may_use": bool(r["I may use this video"]), "making": picked(r, "Media status") != "ready", "files": files_of(r),
                        "by_app": by_app(r), "captions": [{"channel": channel(p), "text": p["Caption"] or ""} for p in posts
                                     if p["Brief"] and p["Brief"][0]["id"] == r["id"]]}
                       for r in reversed(of("briefs"))],
            "findings": [{"id": r["id"], "title": r["Title"], "summary": r["Summary"] or "", "source": r["Source"] or "",
                          "platform": r["Platform"] or "", "seen_on": r["Seen on"], "engagement": r["Engagement"] or "",
                          "status": picked(r, "Status")} for r in reversed(of("evidence")[-300:])],
            "leads": [{"id": r["id"], "name": r["Name"], "company": r["Company"] or "", "email": r["Email"] or "", "stage": r["Stage"] or "",
                       "intent": r["Intent"] or "", "reply": r["Last reply"] or "", "needs_you": r["Needs you"], "meeting": r["Meeting"] or "",
                       "updated": r["Updated"]} for r in sorted(of("leads"), key=lambda r: r["Updated"] or "", reverse=True)[:300]],
            "results": [{"title": r["Title"], "caption": (captions.get(i) or {}).get("Caption") or "", "measured_on": r["Measured on"],
                         **{k.lower(): float(r[k] or 0) for k in ("Views", "Clicks", "Replies", "Likes")}}
                        for i, r in sorted(latest.items(), key=lambda x: -float(x[1]["Views"] or 0))[:100]],
            "deals": crm.deals(slug), "research": self.hub.tools().jobs.get(slug), "paid": self.file(slug).get("ai", {}).get("monthly_limit", generate.USUAL_LIMIT) > 0}

    def see_numbers(self, slug):
        """New views, clicks, replies and likes per day, and all workspaces next to each other. Read again after ten minutes."""
        when, tables = self.hub.counted
        if time.time() - when > 600:
            tables = {t: self.rows.list(t) for t in ("results", "content", "briefs", "leads", "brands")}
            self.hub.counted = (time.time(), tables)
        ids = {r["Slug"]: r["id"] for r in tables["brands"]}
        self.file(slug)
        return {**analytics.workspace(tables, ids.get(slug), files_of),
                "ventures": analytics.ventures(tables, [{"slug": b["slug"], "name": b["name"], "id": ids[b["slug"]]} for b in brands.load() if b["slug"] in ids])}

    def see_settings(self, slug):
        return {"brand": self.file(slug), "usual_limit": generate.USUAL_LIMIT, "spent": generate.spent(self.rows, self.hub.tools().brand(slug)["id"]) if self.file(slug).get("active", True) else None,
                "look": brands.LOOK, "music": brands.MUSIC, "voices": brands.VOICES,
                "platforms": list(brands.PLATFORMS), "sources": sorted(brands.SOURCES)}

    def see_channels(self):
        """The channels in Postiz, so nobody has to copy IDs by hand."""
        key = self.hub.settings.need("POSTIZ_API_KEY", "Add your Postiz key first.")
        if not self.hub.power.wake("posting"):
            return {"starting": "Postiz"}
        found = request("GET", f"{self.hub.settings.postiz_url}/integrations", headers={"Authorization": key})
        return [{"id": c["id"], "name": c["name"], "platform": c["identifier"], "group": (c.get("customer") or {}).get("name") or "",
                 "broken": bool(c.get("disabled") or c.get("refreshNeeded"))} for c in found]

    def see_health(self):
        """Only what a person still has to do or repair. A part that sleeps is fine."""
        s, out = self.hub.settings, []

        def add(name, ready, fix):
            out.append({"name": name, "ready": bool(ready), "fix": "" if ready else fix})

        if any(b.get("ai", {}).get("writer", "model") == "model" for b in brands.load()):
            add("AI model", ai.ready(s), "Add a key under Connections, or let your AI app write in every workspace.")
        add("Postiz key", s.get("POSTIZ_API_KEY"), "Add it under Connections, so drafts can be made.")
        if not posts.public_storage(s):
            used = sorted({c["platform"].split("-")[0].title() for b in brands.load() if b.get("active", True) for c in b.get("channels", []) if c.get("platform") in posts.FETCH and c.get("postiz_channel_id")})
            if used:
                add("Pictures on the internet", False, f"{', '.join(used)} can only post pictures and videos from a public address. See Instagram pictures in docs/setup.md.")
        now = self.hub.power.parts()
        for part in now["parts"]:
            if part["state"] in ("error", "away"):
                add(part["name"], False, f"It did not start. {part['error']}" if part["error"] else "It does not run, or is still starting.")
        return out

    def see_day(self):
        return {**self.hub.day.about(), "machine": self.hub.machine.about()}

    def do_day(self, given):
        """Starts today's round, or saves the time at which it starts by itself."""
        if "at" in given:
            self.hub.day.choose(str(given["at"] or ""))
            return {"message": "Saved."}
        return {"message": self.hub.day.start()}

    def do_machine(self, given):
        """Keeps the server on for longer, or lets it go now."""
        server = self.hub.machine
        if not server.on:
            raise Problem("This is only for a rented server.")
        if given.get("do") == "stay":
            server.stay, server.go = time.time() + 3600, False
            return {"message": "It stays on for one more hour."}
        if given.get("do") == "off":
            if server.post_is_close():
                raise Problem("A post goes out soon, so it stays on until then.")
            server.stay, server.go = 0, True
            return {"message": "It saves a copy of your data and switches off in about a minute."}
        raise Problem("Choose what to do.")

    def see_activity(self):
        """What happened in all workspaces, newest first."""
        names = {r["Slug"]: r["Name"] for r in self.rows.list("brands")}
        return [{"text": e["Text"], "kind": e["Kind"], "who": e["Who"], "when": e["When"], "brand": names.get(e["Brand"][0]["value"], "") if e["Brand"] else ""}
                for e in reversed(self.rows.list("events")[-400:])]

    def see_data(self, table):
        """Any table as plain text, for the Data page and for a CSV file."""
        fields = [f["name"] for f in store.TABLES.get(table, [])]
        if not fields:
            raise Problem("There is no such table.")

        def words(v):
            return ", ".join(str(x["value"]) for x in v) if isinstance(v, list) else v["value"] if isinstance(v, dict) else "" if v is None else "yes" if v is True else "no" if v is False else str(v)
        return {"tables": list(store.TABLES), "fields": fields, "rows": [[r["id"], *(words(r[f]) for f in fields)] for r in self.rows.list(table)]}

    def do_skill(self, given):
        """Accepts or rejects a skill that was checked."""
        row = next((r for r in self.rows.list("skills") if r["id"] == given.get("id")), None)
        if not row or given.get("choice") not in ("accepted", "rejected"):
            raise Problem("Choose accept or reject.")
        if given["choice"] == "accepted" and not row["Commit"]:
            raise Problem(f'This skill was not checked yet. Run "python3 ge.py skills check {row["Repo"]}" first.')
        self.rows.change("skills", row["id"], {"Status": given["choice"]})
        return {"ok": True}

    def see_parts(self):
        return self.hub.power.parts()

    def do_part(self, part, given):
        """When a part runs: only when needed, always, or never."""
        self.hub.power.choose(part, given.get("mode"))
        self.hub.power.decide(self.hub.needs())
        return self.hub.power.parts()

    def do_wake(self, part, given):
        """You open a tool. It stays awake while you use it."""
        if part not in power.PARTS:
            raise Problem("There is no such part.")
        return {"ready": self.hub.power.wake(part, 900 if given.get("app") else 2700 if self.hub.machine.on else 7200, you=not given.get("again")), "name": power.PARTS[part]["name"], "starts": self.hub.power.start_time(part), "keeper": self.hub.power.keeper() is not None}

    def do_crm_key(self, slug, given):
        self.file(slug)
        if not self.hub.power.wake("crm", 900):
            raise Problem("Twenty is starting. Try again in a minute.")
        try:
            crm.connect(self.hub.settings, slug, str(given.get("key") or "").strip())
        except OSError:
            raise Problem("Twenty did not answer. Is it switched on, and has it started?") from None
        self.hub.synced = 0
        return {"ok": True}

    def do_crm_off(self, slug, _):
        self.file(slug)
        crm.disconnect(slug)
        return {"ok": True}

    def see_connections(self):
        """Everything except the keys."""
        data, names = generate.load(), {r["id"]: r["Name"] for r in self.rows.list("brands")}
        s = self.hub.settings
        return {"openrouter": bool(generate.key(s)), "words": s.get("LLM_MODEL"), "mcp": [{k: c[k] for k in ("id", "name", "url")} for c in data["mcp"]], "use": data["use"],
                "spending": [{"name": name, **generate.spent(self.rows, i)} for i, name in names.items()], "hub": f"{s.hub_url}/mcp", "model_ready": ai.ready(s),
                "base": s.get("LLM_BASE_URL"), "services": ai.SERVICES, "has": {"model": bool(s.get("LLM_API_KEY")), "postiz": bool(s.get("POSTIZ_API_KEY")), "x": bool(s.get("X_BEARER_TOKEN"))},
                "apps": [{"name": n, "version": c.get("version", ""), "ago": round(time.time() - c["last"])} for n, c in self.hub.clients.items()],
                "writers": [{"slug": b["slug"], "name": b["name"], "writer": b.get("ai", {}).get("writer", "model")} for b in brands.load()],
                "crm": {"on": self.hub.power.mode("crm") != "off", "linked": list(crm.keys())}}

    def see_models(self, kind):
        return generate.models(self.hub.settings, kind)

    def see_tools(self, ident):
        return generate.tools(ident, "video")

    # ---- Changing ----

    def try_model(self, given):
        """The settings as they would be with this service, key and model. The old key never goes to another service."""
        s = self.hub.settings
        base, token, model = (str(given.get(k) or "").strip() for k in ("base", "key", "model"))
        base = mcp.checked(base).rstrip("/")
        local = urlsplit(base).hostname in ("localhost", "127.0.0.1", "::1")
        if not token:
            if s.get("LLM_API_KEY") and base == s.get("LLM_BASE_URL").rstrip("/"):
                token = s.get("LLM_API_KEY")
            elif local:
                token = "local"
        return base, token, model

    def do_list_models(self, given):
        base, token, _ = self.try_model(given)
        try:
            return ai.models(base, token)
        except HttpError as error:
            raise Problem("Paste the key first." if error.status in (401, 403) else f"This service did not give a list of models ({error.status}).") from None

    def do_model(self, given):
        """Asks the model one short question first. The key is only saved when it answers."""
        base, token, model = self.try_model(given)
        if not token or not model:
            raise Problem("Paste the key of this service." if not token else "Choose a model.")
        if not re.fullmatch(r"[!-~]+", token + model):
            raise Problem("A key and a model name have no spaces.")
        wanted = {"LLM_BASE_URL": base, "LLM_API_KEY": token, "LLM_MODEL": model}

        class Trial(dict):
            need = dict.get
        try:
            answer = ai.ask(Trial(wanted), "You test a connection.", "Answer with the one word: ready", timeout=90)
        except OSError:
            raise Problem("This service did not answer. Is it running, and is the address right?") from None
        self.hub.settings.save_keys(wanted)
        return {"answer": answer[:80]}

    def do_postiz_key(self, given):
        token = str(given.get("key") or "").strip()
        if not re.fullmatch(r"[!-~]{8,500}", token):
            raise Problem("Paste the key from Postiz.")
        if not self.hub.power.wake("posting"):
            raise Problem("Postiz is starting. Try again in a minute.")
        try:
            found = request("GET", f"{self.hub.settings.postiz_url}/integrations", headers={"Authorization": token})
        except HttpError as error:
            if error.status == 401:
                raise Problem("Postiz did not accept this key.") from None
            raise
        self.hub.settings.save_keys({"POSTIZ_API_KEY": token})
        return {"channels": len(found)}

    def do_x_key(self, given):
        self.hub.settings.save_keys({"X_BEARER_TOKEN": str(given.get("key") or "").strip()})
        return {"ok": True}

    def do_connect_app(self, given):
        """The command that connects an AI app, with the key of the hub in it. That key can suggest and make drafts, never approve."""
        address, token = f"{self.hub.settings.hub_url}/mcp", self.hub.token
        return {"claude": {"command": f'claude mcp add --scope user --transport http growth-engine {address} --header "Authorization: Bearer {token}"'},
                "codex": {"command": f"echo \"export GROWTH_HUB_TOKEN='{token}'\" >> ~/.zshrc && source ~/.zshrc\ncodex mcp add growth-engine --url {address} --bearer-token-env-var GROWTH_HUB_TOKEN"},
                }.get(given.get("app")) or {"command": f"Address: {address}\nHeader:  Authorization: Bearer {token}"}

    def do_openrouter_key(self, given):
        token = str(given.get("key") or "").strip()
        if token and not re.fullmatch(r"[!-~]{16,300}", token):
            raise Problem("That does not look like an OpenRouter key.")
        with self.lock:
            generate.save({**generate.load(), "key": token})
        return {"ok": True}

    def do_connect(self, given):
        with self.lock:
            return {"id": generate.add_connection(*(str(given.get(k) or "") for k in ("name", "url", "auth", "key")))}

    def do_disconnect(self, given):
        with self.lock:
            generate.remove_connection(given.get("id"))
        return {"ok": True}

    def do_use(self, kind, given):
        with self.lock:
            generate.choose(kind, given.get("use"))
        return {"ok": True}

    def do_writer(self, slug, given):
        brand = self.file(slug)
        return self.save({**brand, "ai": {**brand.get("ai", {}), "writer": given.get("writer")}})

    def do_try(self, given):
        """Makes one real picture, so you see what you get. It costs what one picture costs."""
        prompt = " ".join(str(given.get("prompt") or "").split())[:700]
        if len(prompt) < 5:
            raise Problem("Say what the picture should show.")
        data, cost, service = generate.picture(self.hub.settings, prompt, "4:5")
        generate.note(self.rows, None, "Test picture", "picture", service, cost)
        kind = generate.ending(data)
        return {"picture": f"data:image/{'jpeg' if kind == 'jpg' else kind};base64,{base64.b64encode(data).decode()}", "cost": cost, "service": service}

    def own(self, table, slug, row_id):
        """The row, but only if it belongs to this one workspace."""
        row = next((r for r in self.hub.tools().of(table, slug) if r["id"] == row_id), None)
        if not row:
            raise Problem("This is not in this workspace anymore. Reload the page.")
        return row

    def do_brief(self, slug, given):
        """Creates or changes an idea."""
        text = {k: str(given.get(k) or "").strip() for k in ("title", "angle", "offer", "format", "source_video")}
        from .hub import FORMATS
        if not text["title"] or text["format"] not in FORMATS:
            raise Problem("Give the idea a title and a format.")
        if text["format"] == "clips" and not research.clean_url(text["source_video"]):
            raise Problem("Add the full link of the long video.")
        if text["format"] != "clips" and not text["angle"]:
            raise Problem("Say what this post should tell people.")
        visuals = given.get("visuals") or "design"
        if visuals not in ("design", "pictures", "clip") or (visuals == "clip" and text["format"] != "video"):
            raise Problem("An AI video opening only works for videos.")
        if text["format"] in ("text", "clips"):
            visuals = "design"
        if visuals != "design":
            generate.chosen("video" if visuals == "clip" else "picture")
        values = {"Visuals": visuals, "Title": text["title"][:150], "Angle": text["angle"][:2000], "Offer": text["offer"][:500], "Format": text["format"],
                  "Source video": text["source_video"], "I may use this video": given.get("may_use") is True}
        if not given.get("id"):
            brand = self.hub.tools().brand(slug)
            return {"id": self.rows.add("briefs", {**values, "Brand": [brand["id"]], "Status": "draft"})["id"]}
        row = self.own("briefs", slug, given["id"])
        if picked(row, "Status") not in ("draft", "error", "rejected"):
            raise Problem("This idea is already being made. Reject it first if you want to change it.")
        clip = any("/clip-" in f["path"] for f in files_of(row))
        if clip and values["Format"] != "video":
            raise Problem("A clip from a long video has to stay a video.")
        if not clip and any((row[k] or "") != values[k] for k in ("Title", "Angle", "Offer")) or picked(row, "Format") != values["Format"] \
                or (picked(row, "Visuals") or "design") != visuals:
            generate.forget(row["id"])
            values.update({"Media": "", "Media status": None, "Words ready": False})  # old pictures no longer fit the new words
            for post in self.hub.tools().of("content", slug):
                if not post["Postiz post ID"] and [b["id"] for b in post["Brief"]] == [row["id"]]:
                    self.rows.change("content", post["id"], {"Caption": "", "Status": "writing"})
        self.rows.change("briefs", row["id"], values)
        return {"id": row["id"]}

    def do_decide_brief(self, slug, given):
        row, choice = self.own("briefs", slug, given.get("id")), given.get("choice")
        status = picked(row, "Status")
        if choice == "approve" and status in ("draft", "error", "rejected"):
            if picked(row, "Format") == "clips" and not row["I may use this video"]:
                raise Problem("Confirm first that you may use this video.")
            if picked(row, "Format") != "clips" and not (row["Angle"] or "").strip():
                raise Problem("Say what this post should tell people first.")
            change = {"Status": "approved", "Note": "", "Approved at": store.now(), "Why not": ""}
        elif choice == "reject" and status in ("draft", "error", "approved"):
            why = " ".join(str(given.get("why") or "").split())[:200]
            change = {"Status": "rejected", "Note": "", "Approved at": store.now(), "Why not": why}
        elif choice == "restore" and status == "rejected":
            change = {"Status": "draft", "Note": ""}
        elif choice == "remake" and status in ("draft", "error", "approved") and not any("/clip-" in f["path"] for f in files_of(row)):
            generate.forget(row["id"])
            change = {"Status": "approved", "Note": "", "Media": "", "Media status": None, "Approved at": store.now()}
        else:
            raise Problem("This idea has moved on. Reload the page.")
        self.rows.change("briefs", row["id"], change)
        said = {"approve": "approved", "reject": "rejected", "restore": "brought back", "remake": "asked for a new version of"}[choice]
        self.rows.note(f'{said} "{row["Title"]}"' + (f": {change['Why not']}" if change.get("Why not") else ""), "decision", row["Brand"][0]["id"], "You")
        self.hub.bell.set()  # the hub looks at once
        return {"ok": True}

    def do_decide_finding(self, slug, given):
        if given.get("choice") not in ("new", "accepted", "rejected"):
            raise Problem("Choose keep or drop.")
        self.rows.change("evidence", self.own("evidence", slug, given.get("id"))["id"], {"Status": given["choice"]})
        return {"ok": True}

    def do_lead_done(self, slug, given):
        self.rows.change("leads", self.own("leads", slug, given.get("id"))["id"], {"Needs you": False})
        return {"ok": True}

    def do_research(self, slug, given):
        topic = str(given.get("topic") or "").strip()
        if len(topic) < 4:
            raise Problem("Say what to search for, in a few words.")
        return {"message": self.hub.tools().research(slug, topic)}

    def do_settings(self, slug, given):
        """Saves the brand file. Only known parts can change, and never the slug."""
        brand = {**self.file(slug), **{k: v for k, v in given.items() if k in EDITABLE}}
        return self.save(brand)

    def do_new_workspace(self, given):
        name = " ".join(str(given.get("name") or "").split())
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
        if not slug:
            raise Problem("Give the workspace a name with letters or digits.")
        if (ROOT / "brands" / f"{slug}.toml").exists():
            raise Problem("Another workspace already has this name.")
        text = lambda k: str(given.get(k) or "").strip()  # noqa: E731
        for key, label in (("audience", "who it is for"), ("offer", "what it offers"), ("tone", "how it should sound")):
            if not text(key):
                raise Problem(f"Say {label}.")
        look = {k: v for k, v in (given.get("look") or {}).items() if k in ("background", "text", "accent")}
        self.save({"slug": slug, "name": name, "audience": text("audience"), "offer": text("offer"), "tone": text("tone"),
                   "language": text("language") or "English", "postiz_group": name, "facts": [], "banned_claims": [],
                   "look": {**brands.LOOK, **look}})
        return {"slug": slug}

    def save(self, brand):
        with self.lock:
            brands.write(brand)
            brands.sync(self.rows, brands.load())
        return {"ok": True}
