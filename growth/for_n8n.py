"""The hub's side door for n8n. n8n holds no AI or Postiz key: it asks here, and the hub adds the key you saved in the app.

It has its own key, made from yours. Nod, Claude Code and Codex do not get it.
"""
import hashlib
import hmac
from urllib.parse import parse_qsl

from . import ai
from .config import Problem
from .http import HttpError, request

PATH = "/for-n8n/"


def key(settings):
    return hmac.new(settings.need("DASHBOARD_KEY", 'Run "python3 ge.py init" to add it.').encode(), b"n8n", hashlib.sha256).hexdigest()


def answer(settings, method, path, query, body):
    """Returns a status and JSON. A status of 500 or higher tells n8n to try again on its next run."""
    try:
        if (method, path) == ("POST", "ai"):
            try:
                return 200, ai.chat(settings, (body or {}).get("messages"))
            except Problem as error:
                return 200, {"problem": str(error)}  # trying again does not help, so the person gets a note
        if (method, path) == ("GET", "hello"):  # every 2 minutes, so the app can show that n8n is running
            return 200, {"ok": True}
        if not settings.get("POSTIZ_API_KEY"):
            return 503, {"message": "The Postiz key is missing. Add it in the app, under Connections."}
        if path not in ("postiz/integrations", "postiz/posts") or method not in ("GET", "POST") or (method == "POST" and path != "postiz/posts"):
            return 404, {"message": "Nothing here"}
        if method == "POST" and (not isinstance(body, dict) or body.get("type") != "draft"):
            return 400, {"message": "Only drafts are allowed."}
        return 200, request(method, f"{settings.postiz_url}/{path.removeprefix('postiz/')}", body, {"Authorization": settings.need("POSTIZ_API_KEY")},
                            params=dict(parse_qsl(query)) or None)
    except HttpError as error:
        return error.status, {"message": error.body[:500]}
    except (Problem, OSError) as error:
        return 502, {"message": str(error)}
