"""Starts and stops parts of the platform on your computer, as the hub asks. Run it with:  python3 ge.py power

It only knows the parts in power.py and never touches anything else in Docker. The Mac app starts it for you.
"""
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait

from .cloud import Cloud
from .config import ROOT, STATE_DIR, Problem, Settings, app_keys, save_private
from .power import PARTS, read

EVERY = 10
PROFILES = [x for p in PARTS.values() if p.get("profile") for x in ("--profile", p["profile"])]
STALE = 120  # an older wish of the hub is ignored
LOST = 2700  # a rented server does not wait longer than this for a hub that does not answer


def compose(*arguments, timeout=60):
    # Keys that you typed in the app are only in .ge, so OpenShorts gets them this way.
    env = {**os.environ, **{k: v for k, v in app_keys().items() if k.startswith("LLM_")}}
    done = subprocess.run(["docker", "compose", *PROFILES, *arguments], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if done.returncode:
        raise Problem((done.stderr or done.stdout).strip()[-400:] or "Docker did not answer.")
    return done.stdout


def free_memory():
    """How much memory of this computer is free, in percent, or None when it cannot be told."""
    try:
        if sys.platform == "darwin":
            said = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True, timeout=10).stdout
            return int(re.search(r"free percentage:\s*(\d+)%", said).group(1))
        lines = dict(line.split(":", 1) for line in open("/proc/meminfo", encoding="utf-8"))
        return round(100 * int(lines["MemAvailable"].split()[0]) / int(lines["MemTotal"].split()[0]))
    except (OSError, AttributeError, KeyError, ValueError, subprocess.TimeoutExpired):
        return None


def copy_postiz():
    """A copy of your calendar and connected accounts, made each time Postiz goes to sleep. The last 14 days are kept."""
    folder = STATE_DIR / "backups"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    new, path = folder / "postiz.new", folder / f"postiz-{time.strftime('%Y-%m-%d')}.dump"
    new.touch(mode=0o600)
    with new.open("wb") as file:
        done = subprocess.run(["docker", "compose", "exec", "-T", "postiz-db", "pg_dump", "-U", "postiz", "-Fc", "postiz"], cwd=ROOT, stdout=file, stderr=subprocess.PIPE, timeout=300)
    if done.returncode or new.stat().st_size < 100:
        raise Problem(f"Postiz's data could not be copied: {done.stderr[-200:].decode(errors='replace')}")
    new.replace(path)
    for old in sorted(folder.glob("postiz-*.dump"))[:-14]:
        old.unlink()


def look(run=compose):
    """The services that run, and those that also passed their own health check."""
    up, ready = set(), set()
    for line in run("ps", "--format", "json").splitlines():
        for item in (lambda x: x if isinstance(x, list) else [x])(json.loads(line)) if line.strip() else []:
            if item.get("State") == "running":
                up.add(item["Service"])
                if item.get("Health") in ("", None, "healthy"):
                    ready.add(item["Service"])
    return up, ready


class Keeper:
    def __init__(self, run=compose, clock=time.time, say=print, memory=free_memory, copy=None, cloud=None):
        self.memory, self.copy, self.cloud, self.alive, self.leaving = memory, copy, cloud, clock(), False
        self.run, self.clock, self.say, self.errors, self.rest, self.ready = run, clock, say, {}, {}, ()

    def tell(self, ready):
        self.ready = ready
        save_private("keeper.json", {"at": self.clock(), "ready": sorted(ready), "errors": self.errors, "free": self.memory()})

    def round(self):
        said = self.parts()
        if self.cloud:
            self.server(said)
        return said

    def server(self, said):
        """Only on a rented server: does what the hub decided in machine.py."""
        if said == "ok":
            self.alive = self.clock()
        wish = read("wanted.json").get("machine") or {}
        lost = self.clock() - self.alive > LOST
        if said != "ok" and not lost:
            return
        if not lost:
            self.cloud.tell(wish.get("wake_at"))  # also while it runs, so a sudden stop never loses the next post
        if not wish.get("off") and not lost or self.leaving:
            return
        self.say(f"{time.strftime('%H:%M:%S')} " + ("The hub has been silent for too long, so" if lost else "Nothing left to do, so") + " the server saves a copy and switches off", flush=True)
        try:
            self.cloud.save_copy()
        except (Problem, OSError) as error:
            self.say(f"  The copy was not saved: {error}", flush=True)
        self.cloud.switch_off()
        self.leaving = True

    def parts(self):
        up, ready = look(self.run)
        if "hub" not in up:  # you stopped the platform, so leave everything alone
            return "stopped"
        self.tell(ready)
        wish = read("wanted.json")
        if self.clock() - wish.get("at", 0) > STALE or not isinstance(wish.get("awake"), list):
            return "waiting for the hub"
        for part, about in PARTS.items():
            services = about["services"]
            wanted = part in wish["awake"]
            if self.rest.get(part, 0) > self.clock():
                continue
            if wanted and not set(services) <= up:
                self.do(part, f"Waking {about['name']}", "up", "-d", *services, timeout=3600)  # the first time downloads a lot
            elif not wanted and set(services) & up:
                if part == "posting" and self.copy and "postiz-db" in up:
                    try:
                        self.copy()
                    except (Problem, OSError, subprocess.TimeoutExpired) as error:
                        self.say(f"  {error}", flush=True)
                self.do(part, f"{about['name']} goes to sleep", "stop", "-t", "60", *services, timeout=400)
        _, ready = look(self.run)
        self.tell(ready)
        return "ok"

    def do(self, part, words, *arguments, timeout):
        self.say(f"{time.strftime('%H:%M:%S')} {words}", flush=True)
        with ThreadPoolExecutor(1) as pool:
            work = pool.submit(self.run, *arguments, timeout=timeout)
            while not work.done():  # a first download can take long, and the hub should know that somebody is here
                wait([work], timeout=20)
                self.tell(self.ready)
        try:
            work.result()
            self.errors.pop(part, None)
        except (Problem, subprocess.TimeoutExpired) as error:
            self.errors[part] = str(error)[-400:]
            self.rest[part] = self.clock() + 60
            self.say(f"  It did not work, and is tried again in a minute: {self.errors[part]}", flush=True)


def only_one():
    """Two keepers would work against each other. Returns the open lock, or nothing when one is running already."""
    STATE_DIR.mkdir(mode=0o700, exist_ok=True)
    lock = open(STATE_DIR / "keeper.lock", "w")  # noqa: SIM115
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:
        pass
    except OSError:
        return None
    return lock


def version():
    return max(p.stat().st_mtime for p in (ROOT / "growth").glob("*.py"))


def serve():
    lock = only_one()
    if not lock:
        return print("The keeper is already running.")
    settings = Settings()
    server = Cloud(settings) if settings.get("ON_DEMAND").lower() == "true" else None
    mine, keeper = version(), Keeper(copy=copy_postiz, cloud=server)
    print("Parts that nobody needs now go to sleep, and wake up by themselves. Stop this with Ctrl+C.")
    while True:
        try:
            keeper.round()
        except (Problem, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            print(f"{time.strftime('%H:%M:%S')} Docker is not ready: {str(error)[-200:]}", flush=True)
            time.sleep(20)
        time.sleep(EVERY)
        if version() != mine:  # after an update, go on with the new code
            lock.close()
            os.execv(sys.executable, [sys.executable, str(ROOT / "ge.py"), "power"])
