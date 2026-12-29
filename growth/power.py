"""The brain that decides what runs. It is plain rules, so it costs nothing, and every decision has a reason you can read under Activity.

It knows five things:
1. Work. The hub tells it which parts have something to do. A part wakes for real work and sleeps when the last job is done.
2. Order. It waits a moment for more approvals, makes everything in one go, and wakes Postiz only when the files are ready.
3. Your computer. With little free memory it runs one heavy part at a time and lets go sooner.
4. You. It learns when you usually open something and has it ready, and keeps it open as long as you usually need.
5. Your schedule. Postiz always wakes before a scheduled post. When in doubt, it stays awake.

The hub runs inside Docker and cannot start or stop anything itself, on purpose. It writes what it needs in .ge/wanted.json, and the
keeper on your computer (growth/keeper.py) does it. Without a keeper nothing ever sleeps.
"""
import json
import time
from datetime import datetime, timedelta, timezone

from .config import STATE_DIR, Problem, save_private
from .http import HttpError, request, send

PARTS = {
    "makers": {"name": "Pictures and videos", "does": "HyperFrames and the voice", "services": ["video"]},
    "posting": {"name": "Postiz", "does": "Drafts, calendar and publishing", "services": ["postiz", "postiz-door", "postiz-db", "postiz-redis", "temporal"]},
    "clips": {"name": "OpenShorts", "does": "Cuts long videos into clips. A big download, and heavy.", "services": ["openshorts"], "profile": "clips"},
    "crm": {"name": "Twenty", "does": "Customer database: people, companies and deals. Needs about 2 GB while awake.", "services": ["twenty", "twenty-worker", "twenty-db", "twenty-redis"], "profile": "crm"},
    "n8n": {"name": "n8n", "does": "Only for extra workflows of your own. The platform does not need it.", "services": ["n8n"], "profile": "n8n"},
}
MODES = ("auto", "on", "off")
SETTLE, PATIENCE = 45, 180   # waits this long for more approvals, and never longer than this
AFTER_WORK = 45              # seconds a part stays after its last job
AFTER_YOU = 600              # seconds a part stays after you used it, until it has learned better
LONGEST, SHORTEST = 1800, 120
EARLY = 600                  # Postiz wakes at least this long before a post must go out
LATE = 1800                  # and waits this long for a post that did not go out yet
LOOK_AGAIN = 600             # Postiz allows 90 questions an hour, so the schedule is read rarely
FRESH = 90                   # a keeper that was silent for longer is gone
TIGHT = 20                   # percent of free memory below which it gets careful


def read(name):
    try:
        found = json.loads((STATE_DIR / name).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


class Power:
    def __init__(self, settings, clock=time.time, note=lambda words: None):
        self.settings, self.clock, self.note = settings, clock, note
        self.holds, self.held_for, self.why, self.awake, self.waking = {}, {}, {}, [], {}
        self.leaves = {}  # when a part may go
        self.machine = {}  # only on a rented server, see machine.py
        self.queue = read("queue.json")   # {"read": when we last looked, "next": when the next post goes out, "waiting": a post is late}
        self.habits = read("habits.json")  # {"opened": {part: [times]}, "starts": {part: [seconds]}}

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
        self.leaves.pop(part, None)
        if mode != "off":
            self.held_for.pop(part, None)
            self.holds[part] = self.clock() + 900  # start it now, so a first download happens while you look

    def keeper(self):
        """What the keeper said last, or nothing when it is not running."""
        said = read("keeper.json")
        return said if self.clock() - said.get("at", 0) < FRESH else None

    def ready(self, part):
        """True when every service of a part runs. Without a keeper we cannot know, so we just try."""
        said = self.keeper()
        return said is None or set(PARTS[part]["services"]) <= set(said.get("ready", []))

    def tight(self):
        free = (self.keeper() or {}).get("free")
        return free is not None and free < TIGHT

    # ---- You ----

    def wake(self, part, seconds=None, you=False):
        """Keeps a part awake for a while. Returns True when it can be used now."""
        if self.mode(part) == "off":
            raise Problem(f"{PARTS[part]['name']} is switched off. Switch it on under Connections.")
        now = self.clock()
        if you:
            opened = self.habits.setdefault("opened", {}).setdefault(part, [])
            if not opened or now - opened[-1] > 240:
                opened.append(round(now))
                del opened[:-120]
                save_private("habits.json", self.habits)
        self.holds[part] = max(self.holds.get(part, 0), now + (seconds or self.stay(part)))
        self.held_for[part] = "You use it now"
        self.write()
        return self.ready(part)

    def stay(self, part):
        """How long a part stays after you used it: a bit longer than your usual pause between two visits."""
        opened = self.habits.get("opened", {}).get(part, [])
        gaps = sorted(b - a for a, b in zip(opened, opened[1:]) if b - a < 3600)
        usual = gaps[int(len(gaps) * 0.8)] * 1.2 if len(gaps) >= 8 else AFTER_YOU
        return SHORTEST if self.tight() else max(SHORTEST * 2, min(LONGEST, usual))

    def usually_now(self, part):
        """True when you opened this part around this time on at least 4 of the last 10 days, and not yet today."""
        now = datetime.fromtimestamp(self.clock()).astimezone()
        days = set()
        for t in self.habits.get("opened", {}).get(part, []):
            then = datetime.fromtimestamp(t).astimezone()
            ago = (now.date() - then.date()).days
            if ago == 0:
                return False
            minutes = (then.hour * 60 + then.minute) - (now.hour * 60 + now.minute)
            if ago <= 10 and 0 <= minutes <= 15:
                days.add(ago)
        return len(days) >= 4

    # ---- Scheduled posts. Missing one is worse than using memory, so when in doubt Postiz stays awake. ----

    def look_at_queue(self):
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
        found = request("GET", f"{self.settings.postiz_url}/posts", headers={"Authorization": self.settings.need("POSTIZ_API_KEY")}, timeout=20,
                        params={"startDate": stamp(now - timedelta(seconds=LATE)), "endDate": stamp(now + timedelta(days=90))})
        times = [datetime.fromisoformat(p["publishDate"].replace("Z", "+00:00")).timestamp() for p in found["posts"] if p.get("state") == "QUEUE"]
        self.queue = {"read": self.clock(), "next": min((t for t in times if t > self.clock()), default=None), "waiting": any(t <= self.clock() for t in times)}
        save_private("queue.json", self.queue)

    def early(self):
        """Three times as long as Postiz usually needs to start, and never less than 10 minutes."""
        return max(EARLY, 3 * self.start_time("posting"))

    def posts_need_it(self, leaving):
        """Why Postiz has to be awake for a scheduled post, or an empty text."""
        now, soon = self.clock(), self.queue.get("next")
        if not self.settings.get("POSTIZ_API_KEY"):
            return "Add the Postiz key, so it can see when your posts go out and sleep in between"
        age = now - self.queue.get("read", 0)
        # Always look once more just before it may sleep.
        due = age > LOOK_AGAIN or age > 120 and (self.queue.get("waiting") or soon and soon <= now) or age > 60 and leaving
        if due and self.keeper() and self.ready("posting"):
            try:
                self.look_at_queue()
            except (HttpError, OSError, KeyError, TypeError, ValueError, AttributeError):
                return "Your scheduled posts could not be read, so it stays awake"
            soon = self.queue["next"]
        if not self.queue.get("read"):
            return "Looking for scheduled posts"
        if soon and soon + LATE <= now:  # this computer was off when a post had to go out, so what we know is old
            return "Looking for scheduled posts"
        if self.queue.get("waiting") or soon and soon <= now < soon + LATE:
            return "A post is going out"
        if soon and soon - now < self.early():
            return "A post goes out soon"
        return ""

    # ---- The decision ----

    def decide(self, work):
        """"work" is {part: {"why": text, "first": time, "last": time}}: when the oldest and the newest job came in."""
        now, reasons = self.clock(), {}
        mode = {p: self.mode(p) for p in PARTS}
        busy = {p for p in work if mode[p] != "off"}
        for part in PARTS:
            if mode[part] == "off":
                continue
            job, reason, held = work.get(part), "", self.holds.get(part, 0) > now
            running = part in self.awake
            if part == "posting":
                reason = self.posts_need_it(leaving=running and mode[part] != "on" and not job and not held and self.leaves.get(part, 0) <= now)
            if not reason and held:
                reason = self.held_for.get(part, "You switched it on")
            if not reason and mode[part] != "on" and self.usually_now(part) and not self.tight():
                self.holds[part] = now + 1200
                reason = self.held_for[part] = "You usually open it about now"
            if not reason and job:
                others = busy - {part}
                if running:
                    reason = job["why"]
                elif now - job["last"] < SETTLE and now - job["first"] < PATIENCE:
                    self.why[part] = "Waiting a moment for more approvals"
                elif part == "posting" and others & {"makers", "clips"} and now - job["first"] < 1200:
                    self.why[part] = "Waiting until all pictures and videos are made"  # so both do not run at once
                elif self.tight() and any(o in reasons or o in self.awake for o in PARTS if o != part) and now - job["first"] < 3600:
                    self.why[part] = "Memory is low, so it waits for its turn"
                else:
                    reason = job["why"]
            if reason:
                self.leaves[part] = now + (AFTER_WORK if job or part == "posting" else 0)
            elif running and self.leaves.get(part, 0) > now:
                reason = "It just finished"
            if mode[part] == "on":
                reason = "Always on"
            if reason:
                reasons[part] = reason
            elif not job:
                self.why.pop(part, None)
        for part in PARTS:
            if (part in reasons) != (part in self.awake):
                self.note(f"{PARTS[part]['name']} {'woke up' if part in reasons else 'went to sleep'}. " + (reasons.get(part) or ("It is switched off" if mode[part] == "off" else "Nothing left to do")))
        self.why = {**{p: w for p, w in self.why.items() if p in work}, **reasons}
        self.awake = list(reasons)
        self.learn(now)
        self.write()
        return self.awake

    def learn(self, now):
        """Measures how long each part needs to start."""
        if not self.keeper():
            return
        for part in PARTS:
            if part not in self.awake:
                self.waking.pop(part, None)
            elif part not in self.waking:
                self.waking[part] = 0 if self.ready(part) else now
            elif self.waking[part] and self.ready(part):
                times = self.habits.setdefault("starts", {}).setdefault(part, [])
                if now - self.waking[part] < 1800:  # longer is a download
                    times.append(round(now - self.waking[part]))
                    del times[:-10]
                    save_private("habits.json", self.habits)
                self.waking[part] = 0

    def start_time(self, part):
        times = sorted(self.habits.get("starts", {}).get(part, []))
        return times[len(times) // 2] if times else 60

    def write(self):
        """The keeper only believes a fresh file, so a broken hub never puts anything to sleep."""
        awake = [p for p in PARTS if self.mode(p) != "off" and (p in self.awake or self.holds.get(p, 0) > self.clock())]
        save_private("wanted.json", {"at": self.clock(), "awake": awake, **({"machine": self.machine} if self.machine else {})})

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
                        "why": self.why.get(part, ""), "next": self.queue.get("next") if part == "posting" else None, "starts": self.start_time(part)})
        return {"keeper": said is not None, "free": (said or {}).get("free"), "tight": self.tight(), "parts": out}

    def answers(self, part):
        s = self.settings
        address = {"posting": s.postiz_url, "makers": f"{s.render_url}/health", "clips": f"{s.clips_url}/health", "crm": f"{s.twenty_url}/healthz", "n8n": s.n8n_url}[part]
        try:
            send("GET", address, timeout=4)
        except HttpError:
            pass
        except OSError:
            return False
        return True
