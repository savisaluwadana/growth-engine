"""The same idea as power.py, one level higher: when the whole server may switch off, and when it has to be on again.

Only used on a rented server that you pay by the hour (ON_DEMAND=true in .env). On your own computer it does nothing.
The hub decides here, with plain rules. The helper on the server does it (cloud.py), because the hub may not control anything itself.
"""
import time
from datetime import datetime, timedelta

from .config import save_private
from .power import LATE, read

FIRST = 600         # always stays this long after a start
IDLE = 1200         # and this long after you did something in your screens
CLOSE = 2700        # a post within this time is not worth switching off for
START = 600         # the server itself needs up to this long: a timer that looks every 5 minutes, and the start
HOURS = 4           # the usual limit for one day


class Machine:
    def __init__(self, settings, brain, clock=time.time, note=lambda words: None, copy=lambda: None):
        self.settings, self.power, self.clock, self.note, self.copy = settings, brain, clock, note, copy
        self.on = settings.get("ON_DEMAND").lower() == "true"
        self.started, self.here, self.stay, self.go = clock(), 0, 0, False
        self.off, self.why, self.next = False, "", (None, "")
        self.saved = read("machine.json")  # {"day", "used": seconds today, "last", "wake_at", "wake_for"}

    # ---- The day ----

    def limit(self):
        try:
            return max(0.5, float(self.settings.get("HOURS_A_DAY", str(HOURS)))) * 3600
        except ValueError:
            return HOURS * 3600

    def count(self):
        """Adds up how long the server was on today."""
        now = self.clock()
        today = datetime.fromtimestamp(now).date().isoformat()
        if self.saved.get("day") != today:
            self.saved = {**self.saved, "day": today, "used": 0}
        gap = now - self.saved.get("last", now)
        self.saved.update(used=self.saved.get("used", 0) + (gap if 0 < gap < 90 else 0), last=now)

    def daily(self):
        """The next time the day starts by itself, or nothing."""
        chosen = read("day.json").get("at") or ""
        if not chosen:
            return None
        now = datetime.fromtimestamp(self.clock())
        hour, minute = map(int, chosen.split(":"))
        start = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return (start if start > now else start + timedelta(days=1)).timestamp()

    def plan(self):
        """When the server must be on again, and what for."""
        times = []
        if self.power.queue.get("next"):
            times.append((self.power.queue["next"] - self.power.early() - START, "post"))
        if self.daily():
            times.append((self.daily() - START, "day"))
        return min((t for t in times if t[0] > self.clock()), default=(None, ""))

    def started_for(self):
        """Why the server started: for a post, or for you. The plan was written down before it switched off."""
        planned = self.saved.get("wake_at") or 0
        return self.saved.get("wake_for") if -300 < self.started - planned < 1800 else ""

    # ---- The decision ----

    def post_is_close(self):
        now, post = self.clock(), self.power.queue.get("next")
        return bool(self.power.queue.get("waiting") or post and -LATE < post - now < CLOSE + self.power.early())

    def reason(self, work, busy):
        """Why it has to stay on, or an empty text."""
        now = self.clock()
        if self.post_is_close():
            return "A post goes out soon"
        if self.saved.get("used", 0) > self.limit():
            return ""  # the limit wins from everything, except from a post
        if self.go:
            return ""
        if self.stay > now:
            return "You asked it to stay on"
        if busy:
            return busy
        if work:
            return next(iter(work.values()))["why"]
        if now - self.here < IDLE:
            return "You are here"
        if now - self.started < FIRST:
            return "It just started"
        needed = [p for p in self.power.awake if self.power.why.get(p) != "Always on"]
        if needed:
            return self.power.why.get(needed[0]) or "Something still runs"
        return ""

    def decide(self, work, busy=""):
        if not self.on:
            return False
        self.count()
        self.why, self.next = self.reason(work, busy), self.plan()
        off = not self.why
        if off and not self.off:
            limit = self.saved["used"] > self.limit()
            self.note("The server switches off. " + ("It reached the limit for today" if limit else "You asked for it" if self.go else "Nothing left to do")
                      + (f", and starts again {datetime.fromtimestamp(self.next[0]):%A at %H:%M}" if self.next[0] else ""))
            self.copy()
        self.off = off
        self.saved.update(wake_at=self.next[0], wake_for=self.next[1])
        save_private("machine.json", self.saved)
        self.power.machine = {"off": off, "wake_at": self.next[0]}
        self.power.write()
        return off

    def about(self):
        """For your screens."""
        if not self.on:
            return None
        quiet = max(self.here + IDLE, self.started + FIRST)
        return {"why": self.why, "off": self.off, "wake_at": self.next[0], "wake_for": self.next[1], "used": self.saved.get("used", 0), "limit": self.limit(),
                "until": self.stay if self.stay > self.clock() else quiet if self.why in ("You are here", "It just started") else None}
