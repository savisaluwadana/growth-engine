#!/usr/bin/env python3
"""Growth Engine commands. Run "python3 ge.py" to see them all."""
import argparse
import sys

if sys.version_info < (3, 12):
    sys.exit("Growth Engine needs Python 3.12 or newer.")

from growth import ai, brands, hub, keeper, nod, research, results, sales, skills, store
from growth.config import Problem, Settings, create_env
from growth.http import HttpError, Unreachable, request, send


def postiz_channels(settings):
    key = settings.need("POSTIZ_API_KEY", "Create one in Postiz: Settings > Developers > Public API.")
    return request("GET", f"{settings.postiz_url}/integrations", headers={"Authorization": key})


def cmd_init(_):
    added = create_env()
    if added is None:
        return print("Created .env with random passwords. Next: docker compose up -d")
    print(f"Your .env was kept. New lines added: {', '.join(added) or 'none'}.")


def cmd_brands(_):
    settings = Settings()
    count, channels = brands.sync(store.Remote(settings), brands.load())
    print(f"Copied {count} brands and {channels} channels to the platform.")


def cmd_channels(_):
    found = postiz_channels(Settings())
    if not found:
        print("Postiz has no channels yet. Add one in Postiz first.")
    for channel in found:
        group = (channel.get("customer") or {}).get("name", "NO GROUP")
        state = "" if not (channel.get("disabled") or channel.get("refreshNeeded")) else "  (reconnect it in Postiz)"
        print(f'{group}: {channel["name"]}\n    platform = "{channel["identifier"]}"\n'
              f'    postiz_channel_id = "{channel["id"]}"{state}')


def cmd_research(args):
    settings = Settings()
    research.run(store.Remote(settings), settings, brand_file(args.brand), args.mock)
    print("Open Research in your screens, and keep or drop each one." if not args.mock else
          "This was sample data. Drop those findings under Research.")


def brand_file(slug):
    brand = next((b for b in brands.load() if b["slug"] == slug), None)
    if not brand:
        raise Problem(f"There is no brands/{slug}.toml file.")
    return brand


def cmd_hub(args):
    hub.serve(args.host, args.port)


def cmd_power(_):
    keeper.serve()


def cmd_results(_):
    settings = Settings()
    print(f"Saved results for {results.run(settings, store.Remote(settings))} published posts.")


def cmd_sales_setup(args):
    settings, brand = Settings(), brand_file(args.brand)
    home = sales.set_up(settings, brand)
    count = sales.share_problems(store.Remote(settings), args.brand)
    print(f"Sellbird is ready for {brand['name']} in {home.relative_to(sales.ROOT)}. It knows {count} accepted customer problems.\n"
          f"Next: connect the mailbox as described in docs/outreach.md, then run:\n  python3 ge.py sellbird {args.brand} dashboard")
    if not brand["sales"].get("warmup_started"):
        print("warmup_started is empty, so it sends at most 5 emails a day. Set it to the day your mailbox warmup began.")


def cmd_sales_share(args):
    print(f"Gave Sellbird {sales.share_problems(store.Remote(Settings()), args.brand)} accepted customer problems.")


def cmd_sellbird(args):
    sys.exit(sales.run(args.brand, args.arguments or ["dashboard"]))


def cmd_nod_setup(_):
    address = nod.set_up(Settings())
    print(f"Nod is running at {address} and can see your workspaces.\n"
          f"To use the Nod app too, its token is NOD_AUTH_TOKEN in {(nod.SERVER / '.env').relative_to(nod.ROOT)}.\n"
          "Connect an AI model in Nod, then paste nod/setup-prompt.md into its chat to create the bots.")


def cmd_skills(args):
    if args.what == "find":
        if not args.words:
            raise Problem('Say what the skill should do, for example: python3 ge.py skills find "instagram captions"')
        print(skills.find(" ".join(args.words)))
        return print("\nNothing was installed. To check one: python3 ge.py skills check owner/repo")
    rows = store.Remote(Settings())
    if args.what == "install":
        added = skills.install(rows)
        for folder in added:
            print(f"Installed {folder.relative_to(skills.ROOT)}")
        return print("In Nod: Settings > Skills > Import, then paste the SKILL.md." if added else "You have not accepted a skill yet.")
    wanted = [(args.words[0], "", args.words[1] if len(args.words) > 1 else None)] if args.words else \
        [(repo, why, None) for repo, why in skills.STARTERS] + \
        [(r["Repo"], r["Why"] or "", None) for r in rows.list("skills") if not r["Commit"] and (r["Status"] or {}).get("value") == "new"]
    for repo, why, only in dict((w[0], w) for w in wanted).values():
        print(repo)
        for name, level in skills.check(rows, repo, why, only):
            print(f"  {name}: {level}")
    print("Open Data > skills in your screens, read each one, and accept or reject it.")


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

    def own_data():
        rows = store.Remote(settings)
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
        if not ai.ready(settings) and all(b.get("ai", {}).get("writer", "model") == "app" for b in brands.load()):
            return "not needed: your AI app writes for every brand"
        settings.need("LLM_API_KEY")
        return settings.need("LLM_MODEL")

    def reach(address, hint):
        def action():
            try:
                send("GET", address, timeout=10)
            except (HttpError, Unreachable) as error:
                raise Problem(f"{error}. {hint}") from None
            return "running"
        return action

    step("Brand files", brand_files)
    step("Your data", own_data)
    step("Postiz", postiz)
    step("AI model settings", model)
    step("Hub (Nod, Sellbird and makers)", reach(f"{settings.hub_url}/health", 'Run "docker compose up -d".'))
    parts = settings.get("COMPOSE_PROFILES").split(",")
    if "clips" in parts:
        step("OpenShorts (clips)", reach(f"{settings.clips_url}/health", "It may still be starting."))
    sys.exit(1 if bad else 0)


def main():
    parser = argparse.ArgumentParser(prog="ge.py", description="Growth Engine")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, action, text in [
        ("init", cmd_init, "create .env, or add new lines to the one you have"),
        ("channels", cmd_channels, "list your Postiz channels and their IDs"),
        ("brands", cmd_brands, "copy the brand files to the platform"),
        ("research", cmd_research, "search for pain points for one brand"),
        ("check", cmd_check, "check that everything is connected"),
        ("results", cmd_results, "copy views and clicks from Postiz now (the hub does it once a day)"),
        ("sales-setup", cmd_sales_setup, "prepare Sellbird, the sales team, for one brand"),
        ("sales-share", cmd_sales_share, "give Sellbird the customer problems you accepted"),
        ("sellbird", cmd_sellbird, "run any Sellbird command for one brand, such as dashboard"),
        ("nod-setup", cmd_nod_setup, "run Nod as a small server, so the Nod app and the Mac app share it"),
        ("skills", cmd_skills, "find, check or install skills"),
        ("power", cmd_power, "let parts sleep and wake up when they are needed. The Mac app does this for you."),
        ("hub", cmd_hub, "run the hub without Docker"),
    ]:
        sub = commands.add_parser(name, help=text)
        sub.set_defaults(action=action)
        if name == "research":
            sub.add_argument("brand", help="the brand file name without .toml")
            sub.add_argument("--mock", action="store_true", help="use sample data and do not go online")
        if name in ("sales-setup", "sales-share", "sellbird"):
            sub.add_argument("brand", help="the brand file name without .toml")
        if name == "sellbird":
            sub.add_argument("arguments", nargs=argparse.REMAINDER, help="the Sellbird command")
        if name == "skills":
            sub.add_argument("what", choices=["find", "check", "install"])
            sub.add_argument("words", nargs="*", help="what to look for, or owner/repo")
        if name == "hub":
            sub.add_argument("--host", default="127.0.0.1")
            sub.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    try:
        args.action(args)
    except (Problem, HttpError, Unreachable) as error:
        sys.exit(f"Problem: {error}")


if __name__ == "__main__":
    main()
