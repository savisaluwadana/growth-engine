#!/usr/bin/env python3
"""Growth Engine commands. Run "python3 ge.py" to see them all."""
import argparse
import sys

if sys.version_info < (3, 12):
    sys.exit("Growth Engine needs Python 3.12 or newer.")

from growth import baserow, brands, research, workflow
from growth.config import Problem, Settings, create_env, load_state, save_state
from growth.http import HttpError, Unreachable, request


def postiz_channels(settings):
    key = settings.need("POSTIZ_API_KEY", "Create one in Postiz: Settings > Developers > Public API.")
    return request("GET", f"{settings.postiz_url}/integrations", headers={"Authorization": key})


def cmd_init(_):
    create_env()
    print("Created .env with random passwords. Next: docker compose up -d")


def cmd_setup(_):
    settings = Settings()
    try:
        old = load_state()
    except Problem:
        old = None
    save_state(baserow.Admin(settings).set_up(old))
    print(f"Baserow is ready at {settings.baserow_url}. Sign in with BASEROW_EMAIL and BASEROW_PASSWORD from .env.")


def cmd_brands(_):
    settings = Settings()
    count, channels = brands.sync(baserow.Rows(settings, load_state()), brands.load())
    print(f"Copied {count} brands and {channels} channels to Baserow.")


def cmd_channels(_):
    found = postiz_channels(Settings())
    if not found:
        print("Postiz has no channels yet. Add one in Postiz first.")
    for channel in found:
        group = (channel.get("customer") or {}).get("name", "NO GROUP")
        state = "" if not (channel.get("disabled") or channel.get("refreshNeeded")) else "  (reconnect it in Postiz)"
        print(f'{group}: {channel["name"]}\n    platform = "{channel["identifier"]}"\n'
              f'    postiz_channel_id = "{channel["id"]}"{state}')


def cmd_install(_):
    settings = Settings()
    workflow.install(settings, load_state())
    print(f'Installed "{workflow.NAME}" in n8n. It is switched off.\n'
          'If n8n was already running it, run "docker compose restart n8n". Then open n8n, run it by hand, and publish it.')


def cmd_research(args):
    settings = Settings()
    brand = next((b for b in brands.load() if b["slug"] == args.brand), None)
    if not brand:
        raise Problem(f"There is no brands/{args.brand}.toml file.")
    research.run(baserow.Rows(settings, load_state()), settings, brand, args.mock)
    print("Open the evidence table in Baserow and accept or reject each one." if not args.mock else
          "This was sample data. Delete those rows from the evidence table in Baserow.")


def cmd_check(_):
    settings, bad = Settings(), []

    def step(name, action):
        try:
            print(f"OK    {name}: {action()}")
        except (Problem, HttpError, Unreachable) as error:
            bad.append(name)
            print(f"FIX   {name}: {error}")

    def brand_files():
        return f"{len(brands.load())} files are valid"

    def baserow_rows():
        rows = baserow.Rows(settings, load_state())
        return f"{len(rows.list('brands'))} brands, {len(rows.list('briefs'))} briefs"

    def postiz():
        live = {c["id"]: c for c in postiz_channels(settings)}
        for brand in brands.load():
            for channel in brand.get("channels", []):
                cid = channel.get("postiz_channel_id")
                if not cid:
                    continue
                name = f'{brand["slug"]} {channel["platform"]}'
                if cid not in live:
                    raise Problem(f"{name} was not found in Postiz.")
                group = (live[cid].get("customer") or {}).get("name")
                if live[cid]["identifier"] != channel["platform"]:
                    raise Problem(f'{name} is really a {live[cid]["identifier"]} channel.')
                if group != brand["postiz_group"]:
                    raise Problem(f'{name} is in the group "{group}", not "{brand["postiz_group"]}".')
        return f"{len(live)} channels, and every brand uses its own"

    def model():
        settings.need("LLM_API_KEY")
        return settings.need("LLM_MODEL")

    step("Brand files", brand_files)
    step("Baserow", baserow_rows)
    step("Postiz", postiz)
    step("AI model settings", model)
    sys.exit(1 if bad else 0)


def main():
    parser = argparse.ArgumentParser(prog="ge.py", description="Growth Engine")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, action, text in [
        ("init", cmd_init, "create .env with random passwords"),
        ("setup", cmd_setup, "create the Baserow account and tables (safe to run again)"),
        ("channels", cmd_channels, "list your Postiz channels and their IDs"),
        ("brands", cmd_brands, "copy the brand files to Baserow"),
        ("install", cmd_install, "put the workflow in n8n, switched off"),
        ("research", cmd_research, "search for pain points for one brand"),
        ("check", cmd_check, "check that everything is connected"),
    ]:
        sub = commands.add_parser(name, help=text)
        sub.set_defaults(action=action)
        if name == "research":
            sub.add_argument("brand", help="the brand file name without .toml")
            sub.add_argument("--mock", action="store_true", help="use sample data and do not go online")
    args = parser.parse_args()
    try:
        args.action(args)
    except (Problem, HttpError, Unreachable) as error:
        sys.exit(f"Problem: {error}")


if __name__ == "__main__":
    main()
