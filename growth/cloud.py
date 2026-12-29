"""The server's own controls in Azure. Only the helper on the server uses this, never the hub.

The server has an identity that may do three things: switch itself off, write a note on itself about when to wake up, and save copies.
There is no password or key: Azure gives a short pass to programs on the server. The containers cannot ask for it (deploy/azure/vm.sh blocks that).
"""
import json
import os
import tarfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .config import ENV_FILE, ROOT, STATE_DIR, Problem

INSIDE = os.environ.get("GE_AZURE_INSIDE", "http://169.254.169.254")
OUTSIDE = os.environ.get("GE_AZURE_API", "https://management.azure.com")
WEB = "2024-07-01"
open_direct = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def ask(method, url, headers, body=None, timeout=60, direct=False):
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    call = urllib.request.Request(url, data=data, method=method, headers={**({"Content-Type": "application/json"} if isinstance(body, dict) else {}), **headers})
    try:
        with (open_direct if direct else urllib.request.urlopen)(call, timeout=timeout) as answer:
            text = answer.read()
    except urllib.error.HTTPError as error:
        raise Problem(f"Azure said {error.code}: {error.read()[:300].decode(errors='replace')}") from None
    except OSError as error:
        raise Problem(f"Azure did not answer: {error}") from None
    return json.loads(text) if text[:1] in (b"{", b"[") else None


def token(service):
    return ask("GET", f"{INSIDE}/metadata/identity/oauth2/token?api-version=2018-02-01&resource={service}", {"Metadata": "true"}, direct=True)["access_token"]


class Cloud:
    def __init__(self, settings):
        self.settings, self.id, self.told = settings, "", None

    def me(self):
        if not self.id:
            self.id = ask("GET", f"{INSIDE}/metadata/instance/compute?api-version=2021-02-01", {"Metadata": "true"}, direct=True)["resourceId"]
        return self.id

    def call(self, method, path, body=None):
        return ask(method, f"{OUTSIDE}{self.me()}{path}", {"Authorization": f"Bearer {token('https://management.azure.com/')}"}, body if body is not None else b"")

    def tell(self, wake_at):
        """Writes on the server when it must wake up. A timer outside the server reads this every 5 minutes."""
        words = datetime.fromtimestamp(wake_at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if wake_at else "never"
        if words != self.told:
            self.call("PATCH", "/providers/Microsoft.Resources/tags/default?api-version=2021-04-01", {"operation": "Merge", "properties": {"tags": {"wakeAt": words}}})
            self.told = words

    def save_copy(self):
        """One file with everything that is needed to start again on another server. A later one on the same day replaces it."""
        account = self.settings.get("AZURE_STORAGE")
        if not account:
            return
        folder = STATE_DIR / "backups"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / "everything.tar.gz"
        path.touch(mode=0o600)
        with tarfile.open(path, "w:gz") as pack:
            newest = sorted(folder.glob("growth-*.db"))[-1:] + sorted(folder.glob("postiz-*.dump"))[-1:]
            for file in [*newest, ENV_FILE, *(p for p in STATE_DIR.glob("*.json") if p.name not in ("wanted.json", "keeper.json")), *(ROOT / "brands").glob("*.toml")]:
                pack.add(file, f"{file.parent.name if file.parent != ROOT else 'root'}/{file.name}")
        address = os.environ.get("GE_AZURE_STORAGE", f"https://{account}.blob.core.windows.net")
        with path.open("rb") as file:
            ask("PUT", f"{address}/backups/growth-engine-{time.strftime('%Y-%m-%d')}.tar.gz", {
                "Authorization": f"Bearer {token('https://storage.azure.com/')}", "x-ms-version": "2023-11-03", "x-ms-blob-type": "BlockBlob",
                "Content-Type": "application/gzip", "Content-Length": str(path.stat().st_size)}, file, timeout=900)
        path.unlink()

    def switch_off(self):
        """Gives the machine back to Azure. A normal shutdown would keep costing money."""
        self.call("POST", f"/deallocate?api-version={WEB}")


def uptime():
    try:
        return float(open("/proc/uptime", encoding="utf-8").read().split()[0])
    except OSError:
        return 0.0
