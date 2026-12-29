"""Twenty, the customer database. Optional, and off until you switch it on.

Twenty owns people, companies and deals. The hub keeps one row per person with a name, a stage and the link, so your screens also work
while Twenty sleeps. When the two differ, Twenty wins. Each venture has its own workspace in Twenty, with its own key.
"""
import base64
import hashlib
import json
import time
import uuid

from .config import Problem, save_private
from .http import HttpError, request
from .power import read

FILE = "crm.json"
SPACE = uuid.UUID("5d3c1f2e-0b7a-4b51-9a43-6f1f6a2c9e10")
EARLY = {"NEW", "SCREENING"}
WARM = {"interested", "question"}  # the answers that are worth a deal
MOST = 3000


def keys():
    return read(FILE)


def workspace_of(token):
    """A key of Twenty says for which workspace it is."""
    try:
        body = token.split(".")[1]
        said = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return said["workspaceId"]
    except (IndexError, ValueError, KeyError, TypeError):
        raise Problem("This is not an API key of Twenty. In Twenty: Settings, APIs and Webhooks, Create key.") from None


class Twenty:
    def __init__(self, settings, token):
        self.base, self.headers = f"{settings.twenty_url}/rest", {"Authorization": f"Bearer {token}"}

    def call(self, method, path, body=None, **params):
        return request(method, f"{self.base}/{path}", body, self.headers, params=params or None, timeout=30)["data"]

    def find(self, many, field, value):
        clean = str(value).replace('"', "").replace("\\", "")
        found = self.call("GET", many, filter=f'{field}[eq]:"{clean}"', limit=1, depth=0)[many]
        return found[0]["id"] if found else None

    def add(self, one, many, ident, body):
        """With our own ID, so doing it again after a crash changes the same record and never makes a second one."""
        return self.call("POST", many, {"id": str(uuid.uuid5(SPACE, ident)), **body}, upsert="true", depth=0)[f"create{one}"]["id"]

    def all(self, many):
        """Every record, page by page."""
        out, after = [], None
        while len(out) < MOST:
            answer = request("GET", f"{self.base}/{many}", None, self.headers, params={"limit": 60, "depth": 0, **({"starting_after": after} if after else {})}, timeout=30)
            out += answer["data"][many]
            page = answer.get("pageInfo") or {}
            if not page.get("hasNextPage") or not page.get("endCursor"):
                break
            after = page["endCursor"]
        return out


def connect(settings, slug, token):
    """Saves the key of one venture, after a test. Two ventures can never use the same workspace."""
    place, saved = workspace_of(token), keys()
    other = next((s for s, k in saved.items() if s != slug and k["workspace"] == place), None)
    if other:
        raise Problem(f"This key belongs to the Twenty workspace of {other}. Make a separate workspace for this venture, so customers never mix.")
    try:
        Twenty(settings, token).call("GET", "companies", limit=1, depth=0)
    except HttpError as error:
        if error.status in (401, 403):
            raise Problem("Twenty did not accept this key.") from None
        raise
    save_private(FILE, {**saved, slug: {"key": token, "workspace": place}})


def disconnect(slug):
    save_private(FILE, {s: k for s, k in keys().items() if s != slug})


def waiting(rows):
    """The people that Twenty does not know yet, or that have news."""
    linked = keys()
    if not linked:
        return []
    slugs = {b["id"]: b["Slug"] for b in rows.list("brands")}
    return [(slugs[r["Brand"][0]["id"]], r) for r in rows.list("leads")
            if len(r["Brand"]) == 1 and slugs.get(r["Brand"][0]["id"]) in linked and (r["To CRM"] or not r["CRM ID"])]


def give(crm, slug, row):
    """One person to Twenty: the company, the person, the reply as a note, and a deal when they are interested."""
    key, name, change = row["Key"] or f"{slug}|row{row['id']}", (row["Name"] or "Unknown").strip(), {}
    person = row["CRM ID"]
    if not person:
        email, company = (row["Email"] or "").strip().lower(), " ".join((row["Company"] or "").split())
        person = crm.find("people", "emails.primaryEmail", email) if email else None  # someone you added by hand stays as you wrote it
        if not person:
            place = crm.find("companies", "name", company) or crm.add("Company", "companies", f"{slug}|company|{company.lower()}", {"name": company}) if company else None
            first, _, last = name.partition(" ")
            person = crm.add("Person", "people", key, {"name": {"firstName": first, "lastName": last}, **({"emails": {"primaryEmail": email}} if email else {}),
                                                       **({"companyId": place} if place else {})})
        change["CRM ID"] = person
    if row["Last reply"]:
        reply = f"{key}|{hashlib.sha256(row['Last reply'].encode()).hexdigest()}"
        note = crm.add("Note", "notes", reply, {"title": f"Reply from {name}", "bodyV2": {"markdown": row["Last reply"]}})
        crm.add("NoteTarget", "noteTargets", f"{reply}|target", {"noteId": note, "targetPersonId": person})
    if row["Meeting"] or row["Intent"] in WARM or row["CRM deal"]:
        if not row["CRM deal"]:
            change["CRM deal"] = crm.add("Opportunity", "opportunities", f"{key}|deal", {
                "name": row["Company"] or name, "stage": "MEETING" if row["Meeting"] else "NEW", "pointOfContactId": person})
        elif row["Meeting"]:  # only forward, and never over a stage that you chose yourself
            deal = crm.call("GET", f"opportunities/{row['CRM deal']}", depth=0)["opportunity"]
            if deal and deal["stage"] in EARLY:
                crm.call("PATCH", f"opportunities/{row['CRM deal']}", {"stage": "MEETING"}, depth=0)
    return change


def words(stage):
    return (stage or "").replace("_", " ").capitalize()


def take(crm, slug, rows, mine):
    """Stages and names from Twenty. The invented sample deals of a new workspace do not count."""
    deals = [d for d in crm.all("opportunities") if (d.get("createdBy") or {}).get("source") != "SYSTEM"]
    save_private(f"crm-{slug}.json", {"read": time.time(), "deals": [{
        "id": d["id"], "name": d.get("name") or "", "stage": words(d.get("stage")), "closes": (d.get("closeDate") or "")[:10],
        "amount": float((d.get("amount") or {}).get("amountMicros") or 0) / 1e6, "currency": (d.get("amount") or {}).get("currencyCode") or ""} for d in deals]})
    stages = {d["id"]: words(d.get("stage")) for d in deals}
    for row in mine:
        stage = stages.get(row["CRM deal"])
        if stage and stage != row["Stage"]:
            rows.change("leads", row["id"], {"Stage": stage})


def sync(settings, rows, say=print):
    """Both ways, for each venture with a key. A problem in one venture does not stop the others."""
    linked, new, bad = keys(), {}, []
    for slug, row in waiting(rows):
        new.setdefault(slug, []).append(row)
    brands = {b["Slug"]: b["id"] for b in rows.list("brands")}
    for slug, saved in linked.items():
        if slug not in brands:
            continue
        crm = Twenty(settings, saved["key"])
        try:
            for row in new.get(slug, []):
                # The email address now lives in Twenty only.
                rows.change("leads", row["id"], {**give(crm, slug, row), "To CRM": False, "Email": ""})
            take(crm, slug, rows, [r for r in rows.list("leads") if [b["id"] for b in r["Brand"]] == [brands[slug]] and r["CRM ID"]])
            if new.get(slug):
                say(f"Twenty has {len(new[slug])} new or changed people of {slug}")
        except HttpError as error:
            bad.append(f"{slug}: " + ("Twenty does not accept the key anymore. Make a new one." if error.status in (401, 403) else str(error)[:200]))
    if bad:
        raise Problem(" ".join(bad))


def deals(slug):
    return read(f"crm-{slug}.json").get("deals", []) if slug in keys() else None
