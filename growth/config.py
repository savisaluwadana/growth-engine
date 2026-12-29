"""Settings (.env) and local state (.ge/state.json)."""
import json
import os
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path(os.environ.get("GE_STATE_DIR", ROOT / ".ge"))
ENV_FILE = Path(os.environ.get("GE_ENV_FILE", ROOT / ".env"))


class Problem(Exception):
    """An error the person can fix. Shown without a stack trace."""


def read_env(path):
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def create_env():
    if ENV_FILE.exists():
        raise Problem(".env already exists. It was not changed.")
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = re.sub("__RANDOM__", lambda _: secrets.token_hex(24), text)
    ENV_FILE.touch(mode=0o600)
    ENV_FILE.write_text(text, encoding="utf-8")


class Settings:
    def __init__(self):
        if not ENV_FILE.exists():
            raise Problem('There is no .env file yet. Run "python3 ge.py init" first.')
        self.values = {**read_env(ENV_FILE), **{k: v for k, v in os.environ.items() if k.startswith("GE_")}}

    def get(self, key, default=""):
        return self.values.get(key) or default

    def need(self, key, hint=""):
        value = self.get(key)
        if not value:
            raise Problem(f"{key} is empty in .env. {hint}".strip())
        return value

    # Addresses used from this computer.
    @property
    def baserow_url(self):
        return self.get("GE_BASEROW_URL", f"http://localhost:{self.get('BASEROW_PORT', '8085')}")

    @property
    def postiz_url(self):
        return self.get("GE_POSTIZ_URL", f"http://localhost:{self.get('POSTIZ_PORT', '4007')}/api/public/v1")

    # Addresses used by n8n, from inside Docker.
    @property
    def baserow_url_for_n8n(self):
        return self.get("GE_BASEROW_URL", "http://baserow")

    @property
    def postiz_url_for_n8n(self):
        return self.get("GE_POSTIZ_URL", "http://postiz:5000/api/public/v1")


def load_state():
    path = STATE_DIR / "state.json"
    if not path.exists():
        raise Problem('Baserow is not set up yet. Run "python3 ge.py setup" first.')
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(state):
    STATE_DIR.mkdir(mode=0o700, exist_ok=True)
    path = STATE_DIR / "state.json"
    path.touch(mode=0o600)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
