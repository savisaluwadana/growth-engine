"""Creates the Baserow tables and reads and writes rows."""
import json

from .config import Problem
from .http import HttpError, request

DATABASE = "Growth Engine"


def text(name): return {"name": name, "type": "text"}
def long(name): return {"name": name, "type": "long_text"}
def number(name): return {"name": name, "type": "number", "number_decimal_places": 0}
def money(name): return {"name": name, "type": "number", "number_decimal_places": 4}
def yes_no(name): return {"name": name, "type": "boolean"}
def day(name): return {"name": name, "type": "date", "date_format": "ISO"}
def moment(name): return {"name": name, "type": "date", "date_format": "ISO", "date_include_time": True}
def url(name): return {"name": name, "type": "url"}
def link(name, table): return {"name": name, "type": "link_row", "to": table}


def select(name, **options):
    return {"name": name, "type": "single_select",
            "select_options": [{"value": v, "color": c} for v, c in options.items()]}


# The first field of each table is its main column.
TABLES = {
    "brands": [text("Slug"), text("Name"), long("Audience"), long("Offer"), long("Tone"), text("Language"),
               long("Facts"), long("Banned claims"), text("Postiz group"), text("Writer"), yes_no("Active")],
    "channels": [text("Key"), link("Brand", "brands"), text("Platform"), text("Postiz channel ID"),
                 number("Max length"), yes_no("Active")],
    "pain_points": [text("Title"), link("Brand", "brands"), long("Summary"), number("Strength")],
    "evidence": [text("Title"), link("Brand", "brands"), link("Pain point", "pain_points"),
                 select("Status", new="blue", accepted="green", rejected="red"), long("Summary"),
                 url("Source"), text("Platform"), day("Seen on"), text("Engagement"), text("Key")],
    "briefs": [text("Title"), link("Brand", "brands"), link("Pain point", "pain_points"),
               select("Status", draft="gray", approved="blue", drafted="green", error="red", rejected="light-gray"),
               long("Angle"), long("Offer"), long("Note"),
               select("Format", text="gray", image="blue", carousel="purple", video="orange", clips="yellow"),
               select("Visuals", design="gray", pictures="purple", clip="orange"),
               url("Source video"), yes_no("I may use this video"),
               select("Media status", making="yellow", ready="green"), long("Media"), yes_no("Words ready")],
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
}


class Admin:
    """Uses the person's Baserow account. Only needed during setup."""

    def __init__(self, settings):
        self.url = settings.baserow_url
        email, password = settings.need("BASEROW_EMAIL"), settings.need("BASEROW_PASSWORD")
        try:
            answer = request("POST", f"{self.url}/api/user/token-auth/", {"email": email, "password": password})
        except HttpError as error:
            if error.status != 401:
                raise
            try:
                answer = request("POST", f"{self.url}/api/user/", {
                    "name": "Growth Engine", "email": email, "password": password, "authenticate": True})
            except HttpError as failed:
                raise Problem("Could not sign in to Baserow or create the account. Check BASEROW_EMAIL and "
                              f"BASEROW_PASSWORD in .env. Baserow said: {failed.body[:200]}") from None
        self.headers = {"Authorization": f"JWT {answer.get('access_token') or answer['token']}"}

    def call(self, method, path, body=None):
        return request(method, f"{self.url}/api/{path}", body, self.headers)

    def set_up(self, old_state=None):
        """Creates whatever is missing. Safe to run again: it never deletes anything."""
        workspaces = self.call("GET", "workspaces/")
        workspace = workspaces[0] if workspaces else self.call("POST", "workspaces/", {"name": "Growth"})
        apps = self.call("GET", f"applications/workspace/{workspace['id']}/")
        database = next((a for a in apps if a["name"] == DATABASE and a["type"] == "database"), None) or \
            self.call("POST", f"applications/workspace/{workspace['id']}/", {"name": DATABASE, "type": "database"})
        found = {t["name"]: t["id"] for t in self.call("GET", f"database/tables/database/{database['id']}/")}

        for name, fields in TABLES.items():
            if name not in found:
                table = self.call("POST", f"database/tables/database/{database['id']}/",
                                  {"name": name, "data": [[fields[0]["name"]]], "first_row_header": True})
                found[name] = table["id"]

        options = {}
        for name, fields in TABLES.items():
            existing = {f["name"]: f for f in self.call("GET", f"database/fields/table/{found[name]}/")}
            for field in fields:
                if field["name"] not in existing:
                    body = dict(field)
                    if "to" in body:
                        body.update(link_row_table_id=found[body.pop("to")], has_related_field=False)
                    existing[field["name"]] = self.call("POST", f"database/fields/table/{found[name]}/", body)
                old = existing[field["name"]]
                if field["type"] == "single_select":  # choices that are new since the table was made
                    have = {o["value"] for o in old["select_options"]}
                    new = [o for o in field["select_options"] if o["value"] not in have]
                    if new:
                        existing[field["name"]] = self.call("PATCH", f"database/fields/{old['id']}/", {
                            "select_options": [{k: o[k] for k in ("id", "value", "color")} for o in old["select_options"]] + new})
            status = existing.get("Status")
            if status:
                options[name] = {o["value"]: o["id"] for o in status["select_options"]}

        token = (old_state or {}).get("token")
        if not token or not self.token_works(token):
            token = self.call("POST", "database/tokens/", {"name": "growth-engine", "workspace": workspace["id"]})["key"]
        return {"token": token, "tables": {n: found[n] for n in TABLES}, "options": options}

    def token_works(self, token):
        try:
            request("GET", f"{self.url}/api/database/tokens/check/", headers={"Authorization": f"Token {token}"})
            return True
        except HttpError:
            return False


class Rows:
    def __init__(self, settings, state):
        self.base = f"{settings.baserow_url}/api/database/rows/table"
        self.state = state
        self.headers = {"Authorization": f"Token {state['token']}"}

    def _url(self, table, row=None):
        return f"{self.base}/{self.state['tables'][table]}/" + (f"{row}/" if row else "")

    def list(self, table, **equal):
        """All rows, or only those where each given text field equals a value exactly."""
        params = {"user_field_names": "true", "size": 200}
        if equal:
            params["filters"] = json.dumps({"filter_type": "AND", "filters": [
                {"field": field.replace("_", " "), "type": "equal", "value": value} for field, value in equal.items()]})
        rows, page = [], 1
        while True:
            answer = request("GET", self._url(table), headers=self.headers, params={**params, "page": page})
            rows += answer["results"]
            if not answer["next"]:
                return rows
            page += 1

    def add(self, table, values):
        return request("POST", self._url(table), values, self.headers, {"user_field_names": "true"})

    def change(self, table, row, values):
        return request("PATCH", self._url(table, row), values, self.headers, {"user_field_names": "true"})
