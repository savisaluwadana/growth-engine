"""Decides which parts must be awake. Parts that nobody needs sleep, so your computer keeps its memory for you.

The hub runs inside Docker and cannot start or stop anything itself, on purpose. It writes what it needs in .ge/wanted.json, and the
keeper on your computer (growth/keeper.py) does it. Without a keeper nothing ever sleeps, and everything works as before.
"""
import json
import time
from datetime import datetime, timedelta, timezone

from .config import STATE_DIR, Problem, save_private
from .http import HttpError, request, send

# Baserow and the hub are not here: they never sleep.
PARTS = {
    "posting": {"name": "Postiz", "does": "Drafts, calendar and publishing", "services": ["postiz", "postiz-db", "postiz-redis", "temporal", "temporal-db", "temporal-search"]},
    "workflow": {"name": "n8n", "does": "Writes captions and puts drafts in Postiz", "services": ["n8n"]},
    "makers": {"name": "Pictures and videos", "does": "Open Carrusel and HyperFrames", "services": ["carousel", "video"], "profile": "makers"},
    "clips": {"name": "OpenShorts", "does": "Cuts long videos into clips. A big download, and heavy.", "services": ["openshorts"], "profile": "clips"},
    "crm": {"name": "Twenty", "does": "Customer database: people, companies and deals. Needs about 2 GB while awake.", "services": ["twenty", "twenty-worker", "twenty-db", "twenty-redis"], "profile": "crm"},
}
MODES = ("auto", "on", "off")
IDLE = 600        # seconds without work before a part goes to sleep
EARLY = 600       # Postiz wakes this long before a post must go out
LATE = 1800       # and waits this long for a post that did not go out yet
FRESH = 90        # a keeper that was silent for longer is gone


def read(name):
    try:
        found = json.loads((STATE_DIR / name).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


class Power:
    def __init__(self, settings, clock=time.time):
        self.settings, self.clock = settings, clock
        self.holds, self.why = {}, {}
        self.used = dict.fromkeys(PARTS, clock())  # a part that just started is not put to sleep at once
        self.queue = read("queue.json")  # {"read": when we last looked, "next": when the next post goes out, "waiting": a post is late}

    # ---- What you chose, and what is true now ----

    def mode(self, part):
        chosen = read("power.json").get(part)
        if chosen in MODES:
            return chosen
        profile = PARTS[part].get("profile")
        return "auto" if not profile or profile in self.settings.get("COMPOSE_PROFILES").split(",") else "off"

    def choose(self, part, mode):
        if part not in PARTS or mode not in MODES:
            raise Problem("Choose when it should run.")
        save_private("power.json", {**read("power.json"), part: mode})
        self.holds.pop(part, None)
        if mode != "off":
            self.hold(part, 900)  # start it now, so a first download happens while you look

    def keeper(self):
        """What the keeper said last, or nothing when it is not running."""
        said = read("keeper.json")
        return said if self.clock() - said.get("at", 0) < FRESH else None

    def ready(self, part):
        """True when every service of a part runs. Without a keeper we cannot know, so we just try."""
        said = self.keeper()
        return said is None or set(PARTS[part]["services"]) <= set(said.get("ready", []))

    def hold(self, part, seconds):
        self.holds[part] = max(self.holds.get(part, 0), self.clock() + seconds)

    def wake(self, part, seconds=IDLE):
        """Keeps a part awake for a while. Returns True when it can be used now."""
        if self.mode(part) == "off":
            raise Problem(f"{PARTS[part]['name']} is switched off. Switch it on under Connections.")
        self.hold(part, seconds)
        self.write()
        return self.ready(part)

    # ---- Scheduled posts. Missing one is worse than using memory, so when in doubt Postiz stays awake. ----

    def look_at_queue(self):
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
        found = request("GET", f"{self.settings.postiz_url}/posts", headers={"Authorization": self.settings.need("POSTIZ_API_KEY")}, timeout=20,
                        params={"startDate": stamp(now - timedelta(seconds=LATE)), "endDate": stamp(now + timedelta(days=90))})
        times = [datetime.fromisoformat(p["publishDate"].replace("Z", "+00:00")).timestamp() for p in found["posts"] if p.get("state") == "QUEUE"]
        self.queue = {"read": self.clock(), "next": min((t for t in times if t > self.clock()), default=None), "waiting": any(t <= self.clock() for t in times)}
        save_private("queue.json", self.queue)

    def posts_need_it(self):
        """Why Postiz has to be awake for a scheduled post, or an empty text."""
        now, soon = self.clock(), self.queue.get("next")
        if not self.settings.get("POSTIZ_API_KEY"):
            return "Add the Postiz key, so it can see when your posts go out and sleep in between"
        age = now - self.queue.get("read", 0)
        # Postiz allows 90 questions an hour, so this asks rarely, and always once more just before it may sleep.
        due = age > IDLE or age > 120 and (self.queue.get("waiting") or soon and soon <= now) or age > 60 and now - self.used["posting"] >= IDLE
        if due and self.keeper() and self.ready("posting"):
            try:
                self.look_at_queue()
            except (HttpError, OSError, KeyError, TypeError, ValueError, AttributeError):
                return "Your scheduled posts could not be read, so it stays awake"
            soon = self.queue["next"]
        if not self.queue.get("read"):
            return "Looking for scheduled posts"
        if self.queue.get("waiting") or soon and soon <= now < soon + LATE:
            return "A post is going out"
        if soon and soon - now < EARLY:
            return "A post goes out soon"
        return ""

    # ---- The decision ----

    def decide(self, needs):
        """"needs" is {part: reason}, from the hub. Saves what must be awake and why."""
        now, awake = self.clock(), []
        scheduled = self.posts_need_it()
        for part in PARTS:
            mode = self.mode(part)
            reason = needs.get(part) or (scheduled if part == "posting" else "") or ("You use it now" if self.holds.get(part, 0) > now else "")
            if reason:
                self.used[part] = now
            elif now - self.used[part] < IDLE and self.ready(part):
                reason = "It just finished, and sleeps soon"
            if mode == "on":
                reason = "Always on"
            self.why[part] = "" if mode == "off" else reason
            if mode != "off" and reason:
                awake.append(part)
        self.awake = awake
        self.write()
        return awake

    awake = tuple(PARTS)

    def write(self):
        """The keeper only believes a fresh file, so a broken hub never puts anything to sleep."""
        awake = [p for p in PARTS if self.mode(p) != "off" and (p in self.awake or self.holds.get(p, 0) > self.clock())]
        save_private("wanted.json", {"at": self.clock(), "awake": awake, "off": [p for p in PARTS if self.mode(p) == "off"]})

    def parts(self):
        """For your screens."""
        said, out = self.keeper(), []
        for part, about in PARTS.items():
            mode, ready = self.mode(part), self.ready(part)
            error = (said or {}).get("errors", {}).get(part, "")
            wanted = part in self.awake or self.holds.get(part, 0) > self.clock()
            state = "off" if mode == "off" and not (said and ready) else "error" if error and not ready else "awake" if ready else "starting" if wanted else "asleep"
            if said is None and state == "awake":
                state = "awake" if self.answers(part) else "away"
            out.append({"id": part, "name": about["name"], "does": about["does"], "mode": mode, "state": state, "error": error,
                        "why": self.why.get(part, "") if state in ("awake", "starting") else "", "next": self.queue.get("next") if part == "posting" else None})
        return {"keeper": said is not None, "parts": out}

    def answers(self, part):
        s = self.settings
        address = {"posting": s.postiz_url, "makers": f"{s.render_url}/health", "clips": f"{s.clips_url}/health", "crm": f"{s.twenty_url}/healthz", "workflow": s.n8n_url}[part]
        try:
            send("GET", address, timeout=4)
        except HttpError:
            pass
        except OSError:
            return False
        return True
