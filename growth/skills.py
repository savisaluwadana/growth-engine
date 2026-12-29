"""Finds, checks and installs skills. Nothing is used until you accept it in Baserow."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .config import ROOT, Problem

SKILLS_CLI, SCANNER = "skills@1.12.2", "skillspector==2.14.0"
TOOL = ROOT / ".tools" / "skillspector"
APPROVED = ROOT / "approved-skills"
STARTERS = [("coreyhaines31/marketingskills", "Marketing: copy, offers, launches and conversion"),
            ("nextlevelbuilder/ui-ux-pro-max-skill", "Design: UI, UX, brand and banner work")]


def command(*parts, cwd=None, fail="", **extra):
    try:
        done = subprocess.run(parts, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", **extra)
    except FileNotFoundError:
        raise Problem(f"{parts[0]} was not found. Install it first.") from None
    if done.returncode and fail:
        raise Problem(f"{fail}\n{(done.stderr or done.stdout)[-500:]}")
    return done.stdout


def find(words):
    npx = shutil.which("npx")
    if not npx:
        raise Problem("The skill search needs Node.js 22.20 or newer.")
    text = command(npx, "--yes", SKILLS_CLI, "find", words, fail="The skill search did not work.",
                   env={**os.environ, "DISABLE_TELEMETRY": "1"})
    return re.sub(r"\x1b\[[0-9;]*m", "", text).strip()


def install_scanner():
    folder = TOOL / ("Scripts" if os.name == "nt" else "bin")
    if not (TOOL / "ready").exists():
        print("Installing the skill checker (SkillSpector). This takes a minute.")
        command(sys.executable, "-m", "venv", str(TOOL), fail="Could not prepare the skill checker.")
        command(str(folder / "python"), "-m", "pip", "install", "--quiet", SCANNER, fail="Could not install the skill checker.")
        (TOOL / "ready").touch()
    return str(folder / "skillspector")


def download(repo, folder, commit=None):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise Problem('Write the skill\'s home as "owner/repo", as on GitHub.')
    command("git", "init", "--quiet", str(folder), fail="Git did not work.")
    command("git", "-C", str(folder), "fetch", "--quiet", "--depth", "1", f"https://github.com/{repo}", commit or "HEAD",
            fail=f"Could not download {repo}.")
    # No links to files outside the folder, and nothing in it is ever run.
    command("git", "-C", str(folder), "-c", "core.symlinks=false", "checkout", "--quiet", "FETCH_HEAD", fail="Could not open the download.")
    return command("git", "-C", str(folder), "rev-parse", "HEAD").strip()


def name_of(file):
    found = re.search(r"^name:\s*[\"']?([\w .-]+)", file.read_text(encoding="utf-8", errors="replace")[:2000], re.M)
    return (found.group(1).strip() if found else file.parent.name)[:80]


def check(rows, repo, why="", only=None):
    """Scans every skill in a repo and adds each one to the skills table as new."""
    scanner, results = install_scanner(), []
    known = {r["Key"]: r for r in rows.list("skills")}
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "repo"
        commit = download(repo, folder)
        files, seen = sorted(folder.rglob("SKILL.md"), key=lambda f: (len(f.parts), str(f))), set()
        for file in files:
            name = name_of(file)
            if name in seen or (only and name != only):
                continue
            seen.add(name)
            print(f"  checking {name}", flush=True)
            try:
                report = command(scanner, "scan", str(file.parent), "--no-llm", "--format", "json", timeout=900)
                scan = json.loads(report[report.index("{"):report.rindex("}") + 1])
                risk = scan["risk_assessment"]
                notes = "\n".join(f"- {i.get('severity', '')}: {i.get('explanation') or i.get('message') or i.get('pattern') or i.get('id', '')}"[:300]
                                  for i in scan.get("issues", [])[:12])
                level = f"{risk['severity']} ({risk['score']}/100): {risk['recommendation']}"
            except (ValueError, KeyError, subprocess.TimeoutExpired):
                level, notes = "NOT CHECKED", "The checker gave no result. Do not accept this skill."
            inside = file.parent.relative_to(folder).as_posix()
            key = f"{repo}|{name}"
            values = {"Name": name, "Repo": repo, "Folder": inside, "Risk": level, "Scan notes": notes or "Nothing found.", "Commit": commit,
                      "Status": "new"}
            if why:
                values["Why"] = why
            old = known.get(key)
            if old and old["Commit"] == commit and old["Risk"]:
                level += " (already checked)"
            else:  # a new version always needs a new yes
                rows.change("skills", old["id"], values) if old else rows.add("skills", {**values, "Key": key})
            results.append((name, level))
        for row in known.values():  # a suggestion that named only the repo is now replaced by its real skills
            if row["Repo"] == repo and not row["Commit"] and results:
                rows.change("skills", row["id"], {"Status": "rejected", "Scan notes": "Replaced by the checked skills from this repo."})
    if not results:
        raise Problem(f"No skill was found in {repo}.")
    return results


def install(rows):
    """Copies accepted skills, at exactly the version that was checked."""
    added = []
    for row in rows.list("skills"):
        if (row["Status"] or {}).get("value") != "accepted":
            continue
        if not row["Commit"] or not row["Risk"] or row["Risk"].startswith("NOT CHECKED"):
            print(f'{row["Name"]} was skipped: run "python3 ge.py skills check {row["Repo"]}" first.')
            continue
        target = APPROVED / (re.sub(r"[^a-z0-9-]+", "-", row["Name"].lower()).strip("-") or "skill")
        with tempfile.TemporaryDirectory() as temp:
            download(row["Repo"], Path(temp) / "repo", row["Commit"])
            source = (Path(temp) / "repo" / row["Folder"]).resolve()
            if not source.is_relative_to((Path(temp) / "repo").resolve()):
                raise Problem(f"{row['Name']} points outside its own folder.")
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
        rows.change("skills", row["id"], {"Status": "installed"})
        added.append(target)
    return added
