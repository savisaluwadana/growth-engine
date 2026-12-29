"""Runs Nod as a small server on this computer, so the Nod app and our Mac app share the same bots and chats."""
import shutil
import subprocess

from .config import ROOT, Problem, read_env
from .http import HttpError, request

COMMIT = "9c438d2d60bed12514023c0c6cdbcbbf07c08e88"
TOOL = ROOT / ".tools" / "nod"
SERVER = TOOL / "deployment" / "self-host"
HUB = "http://hub:8090/mcp"
# Nod meets only the hub on this network. It cannot reach Baserow, n8n or Postiz.
EXTRA = """services:
  server:
    networks: [backend, control, outbound, growth]
networks:
  growth:
    name: growth-engine-agents
    external: true
"""


def do(*command, cwd=None, fail):
    try:
        if subprocess.run(command, cwd=cwd).returncode:
            raise Problem(fail)
    except FileNotFoundError:
        raise Problem(f"{command[0]} was not found.") from None


def connect(address, token, hub_token, hub=HUB):
    """Gives Nod the hub's tools, the same way its own Connect MCP form does. Done once."""
    done = SERVER / "growth-connected"
    if done.exists():
        return
    headers = {"Authorization": f"Bearer {token}"}
    try:
        made = request("POST", f"{address}/api/apps/mcp", {"name": "Growth Engine", "endpoint": hub, "auth": "bearer"}, headers)
        request("POST", f"{address}/api/apps/discovery/{made['id']}/complete", {"token": hub_token, "accountName": "My workspaces"}, headers)
    except HttpError as error:
        raise Problem(f"Nod is running, but it could not reach your workspaces. Connect it by hand as in docs/nod.md. {error}") from None
    done.touch()


def set_up(settings):
    if not shutil.which("docker"):
        raise Problem("Docker was not found. Install Docker Desktop and start it.")
    if not (TOOL / ".git").exists():
        TOOL.mkdir(parents=True, exist_ok=True)
        do("git", "init", "--quiet", str(TOOL), fail="Git did not work.")
    do("git", "-C", str(TOOL), "fetch", "--quiet", "--depth", "1", "https://github.com/n8n-io/nod", COMMIT, fail="Could not download Nod.")
    do("git", "-C", str(TOOL), "-c", "advice.detachedHead=false", "checkout", "--quiet", COMMIT, fail="Could not open the download of Nod.")
    do("sh", "setup.sh", cwd=SERVER, fail="Nod could not prepare its settings.")
    (SERVER / "growth.yaml").write_text(EXTRA, encoding="utf-8")
    do("docker", "compose", "-f", "compose.yaml", "-f", "growth.yaml", "up", "-d", "--build", "--wait", cwd=SERVER,
       fail="Nod did not start. Give Docker more memory, then try again.")
    values = read_env(SERVER / ".env")
    address = f"http://localhost:{values.get('PORT') or '4310'}"
    connect(address, values["NOD_AUTH_TOKEN"], settings.need("HUB_TOKEN"))
    return address
