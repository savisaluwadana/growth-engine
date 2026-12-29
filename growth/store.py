"""All data of the platform, in one SQLite file. Only the hub opens it. Commands on your computer ask the hub (see Remote).

A row looks the same everywhere: a link is [{"id": 1, "value": "name"}], a choice is {"value": "draft"} or None.
"""
import hashlib
import hmac
import json
import os
import sqlite3
import threading
from datetime import date, datetime, timezone
from pathlib import Path

from .config import STATE_DIR, Problem
from .http import HttpError, request

DATA = Path(os.environ.get("GE_DATA", STATE_DIR))
KEEP_BACKUPS = 14


def text(name): return {"name": name, "type": "text"}
def long(name): return {"name": name, "type": "text"}
def number(name): return {"name": name, "type": "number"}
def money(name): return {"name": name, "type": "number"}
def yes_no(name): return {"name": name, "type": "boolean"}
def day(name): return {"name": name, "type": "date"}
def moment(name): return {"name": name, "type": "moment"}
def url(name): return {"name": name, "type": "text"}
def link(name, table): return {"name": name, "type": "link", "to": table}
def select(name, **options): return {"name": name, "type": "select", "options": list(options)}


# The first field of each table is its main column.
TABLES = {
    "brands": [text("Slug"), text("Name"), long("Audience"), long("Offer"), long("Tone"), text("Language"),
               long("Facts"), long("Banned claims"), text("Postiz group"), text("Writer"), yes_no("Active")],
    "channels": [text("Key"), link("Brand", "brands"), text("Platform"), text("Postiz channel ID"),
                 number("Max length"), yes_no("Active")],
    "evidence": [text("Title"), link("Brand", "brands"),
                 select("Status", new="blue", accepted="green", rejected="red"), long("Summary"),
                 url("Source"), text("Platform"), day("Seen on"), text("Engagement"), text("Key")],
    "briefs": [text("Title"), link("Brand", "brands"),
               select("Status", draft="gray", approved="blue", drafted="green", error="red", rejected="light-gray"),
               long("Angle"), long("Offer"), long("Note"),
               select("Format", text="gray", image="blue", carousel="purple", video="orange", clips="yellow"),
               select("Visuals", design="gray", pictures="purple", clip="orange"),
               url("Source video"), yes_no("I may use this video"),
               select("Media status", making="yellow", ready="green"), long("Media"), yes_no("Words ready"), moment("Approved at"), text("Why not")],
    "content": [text("Key"), link("Brand", "brands"), link("Brief", "briefs"), link("Channel", "channels"),
                select("Status", writing="gray", ready="blue", drafted="green"), long("Caption"),
                text("Postiz post ID"), moment("Drafted at")],
    "results": [text("Title"), link("Brand", "brands"), link("Content", "content"), day("Measured on"),
                number("Views"), number("Clicks"), number("Replies"), number("Likes"), long("All numbers"), text("Key")],
    "leads": [text("Name"), link("Brand", "brands"), text("Company"), text("Email"), text("Stage"), text("Intent"),
              long("Last reply"), yes_no("Needs you"), text("Meeting"), yes_no("Learned"), moment("Updated"), text("Key"),
              text("CRM ID"), text("CRM deal"), yes_no("To CRM")],
    "spending": [text("Title"), link("Brand", "brands"), text("What"), text("Service"), money("Cost"), moment("When")],
    "skills": [text("Name"), select("Status", new="blue", accepted="green", rejected="red", installed="gray"),
               text("Repo"), text("Folder"), long("Why"), text("Risk"), long("Scan notes"), text("Commit"), text("Key")],
    # What happened, and why. The AI gets a short summary of it, and you see it under Activity.
    "events": [text("Text"), link("Brand", "brands"), text("Kind"), text("Who"), moment("When")],
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Rows:
    def __init__(self, file=None):
        self.file = Path(file or DATA / "growth.db")
        self.lock = threading.RLock()
        self.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.base = sqlite3.connect(self.file, check_same_thread=False, isolation_level=None)
        self.file.chmod(0o600)
        self.base.execute("PRAGMA journal_mode=WAL")
        self.base.execute("PRAGMA synchronous=FULL")
        for table in TABLES:
            self.base.execute(f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)")

    def fields(self, table):
        if table not in TABLES:
            raise Problem(f"There is no table {table}.")
        return {f["name"]: f for f in TABLES[table]}

    def list(self, table, **equal):
        """All rows, or only those where each given text field equals a value exactly."""
        fields = self.fields(table)
        with self.lock:
            found = self.base.execute(f"SELECT id, data FROM {table} ORDER BY id").fetchall()
            names = {}
            for field in fields.values():
                if field["type"] == "link" and field["to"] not in names:
                    main = TABLES[field["to"]][0]["name"]
                    names[field["to"]] = {i: json.loads(d).get(main) or "" for i, d in self.base.execute(f"SELECT id, data FROM {field['to']}")}
        out = []
        for ident, data in found:
            data = json.loads(data)
            if any((data.get(k.replace("_", " ")) or "") != v for k, v in equal.items()):
                continue
            row = {"id": ident}
            for name, field in fields.items():
                value = data.get(name)
                if field["type"] == "link":
                    value = [{"id": i, "value": names[field["to"]][i]} for i in value or [] if i in names[field["to"]]]
                elif field["type"] == "select":
                    value = {"value": value} if value else None
                elif field["type"] == "boolean":
                    value = bool(value)
                row[name] = value
            out.append(row)
        return out

    def checked(self, table, values):
        fields, out = self.fields(table), {}
        for name, value in values.items():
            kind = fields.get(name, {}).get("type")
            if kind is None:
                raise Problem(f"{table} has no field {name}.")
            if kind == "select" and value not in (None, *fields[name]["options"]):
                raise Problem(f"{name} cannot be {value}.")
            if kind == "link" and not (isinstance(value, list) and all(type(i) is int for i in value)):
                raise Problem(f"{name} needs a list of row numbers.")
            if kind == "number" and value not in (None, ""):
                value = float(value)
                value = int(value) if value.is_integer() else value
            if kind == "date" and value:
                value = date.fromisoformat(str(value)[:10]).isoformat()
            if kind == "moment" and value:
                datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if kind == "boolean":
                value = bool(value)
            out[name] = None if value == "" and kind in ("number", "date", "moment") else value
        return out

    def add(self, table, values):
        with self.lock:
            done = self.base.execute(f"INSERT INTO {table} (data) VALUES (?)", (json.dumps(self.checked(table, values), ensure_ascii=False),))
            return {"id": done.lastrowid}

    def change(self, table, row, values):
        with self.lock:
            found = self.base.execute(f"SELECT data FROM {table} WHERE id = ?", (row,)).fetchone() if self.fields(table) else None
            if not found:
                raise Problem("This row does not exist anymore.")
            self.base.execute(f"UPDATE {table} SET data = ? WHERE id = ?", (json.dumps({**json.loads(found[0]), **self.checked(table, values)}, ensure_ascii=False), row))
            return {"id": row}

    def note(self, words, kind="platform", brand=None, who="The platform"):
        """One line in the history."""
        self.add("events", {"Text": " ".join(str(words).split())[:300], "Kind": kind, "Who": who[:60], "When": now(), "Brand": [brand] if brand else []})
        with self.lock:
            self.base.execute("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - 3000")

    def back_up(self, folder=STATE_DIR / "backups", again=False):
        """One copy a day, for two weeks. "again" makes today's copy new."""
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        copy = folder / f"growth-{date.today().isoformat()}.db"
        if copy.exists() and not again:
            return False
        copy.unlink(missing_ok=True)
        with self.lock:
            self.base.execute("VACUUM INTO ?", (str(copy),))
        copy.chmod(0o600)
        for old in sorted(folder.glob("growth-*.db"))[:-KEEP_BACKUPS]:
            old.unlink()
        return True


# ---- For commands on your computer, such as "ge.py research" ----

PATH = "/for-ge/rows"


def key(settings):
    return hmac.new(settings.need("DASHBOARD_KEY", 'Run "python3 ge.py init" to add it.').encode(), b"ge", hashlib.sha256).hexdigest()


def serve(rows, given):
    """The hub's side of Remote."""
    action = given.get("do")
    if action == "list":
        return rows.list(given["table"], **given.get("equal", {}))
    if action == "add":
        return rows.add(given["table"], given["values"])
    if action == "change":
        return rows.change(given["table"], given["row"], given["values"])
    raise Problem("Unknown action.")


class Remote:
    """The same three actions, through the hub, so two programs never open the file at once."""

    def __init__(self, settings):
        self.settings = settings

    def ask(self, **given):
        try:
            return request("POST", f"{self.settings.hub_url}{PATH}", given, {"Authorization": f"Bearer {key(self.settings)}"})
        except HttpError as error:
            raise Problem(error.body[:300]) from None
        except OSError:
            raise Problem("The platform is not running. Start it with the Mac app, or with: docker compose up -d") from None

    def list(self, table, **equal):
        return self.ask(do="list", table=table, equal=equal)

    def add(self, table, values):
        return self.ask(do="add", table=table, values=values)

    def change(self, table, row, values):
        return self.ask(do="change", table=table, row=row, values=values)
