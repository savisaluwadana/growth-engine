"""A small MCP client, so the hub can use outside services that make pictures and videos."""
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .config import Problem, Trouble

VERSION = "2025-11-25"
LIMIT = 120_000_000  # bytes in one answer


def addresses(host):
    try:
        return [ipaddress.ip_address(a[4][0].split("%")[0]) for a in socket.getaddrinfo(host, None)]
    except (OSError, ValueError):
        raise Problem(f"The address {host} was not found.") from None


def checked(url):
    """https anywhere, or http only on your own computer and network."""
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise Problem("Give the full address of the MCP server, such as https://mcp.example.com/mcp.")
    if parts.scheme == "http" and parts.hostname not in ("localhost", "host.docker.internal") and any(a.is_global for a in addresses(parts.hostname)):
        raise Problem("An address on the internet must start with https.")
    return url


def reachable(url):
    """Inside Docker, "localhost" would be the hub itself, so it points to your computer instead."""
    if os.environ.get("GE_IN_DOCKER") and urlsplit(url).hostname in ("localhost", "127.0.0.1"):
        return re.sub(r"//(localhost|127\.0\.0\.1)", "//host.docker.internal", url, count=1)
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # a key must never follow a redirect


class Client:
    def __init__(self, connection, timeout=300):
        self.url, self.timeout, self.next = reachable(connection["url"]), timeout, 0
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if connection.get("key"):
            name, value = ("X-API-Key", connection["key"]) if connection.get("auth") == "x-api-key" else ("Authorization", f"Bearer {connection['key']}")
            self.headers[name] = value
        host = urlsplit(self.url).hostname
        handlers = [NoRedirect()] + ([urllib.request.ProxyHandler({})] if host in ("localhost", "127.0.0.1", "host.docker.internal") else [])
        self.opener = urllib.request.build_opener(*handlers)
        info = self.call("initialize", {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "growth-engine", "version": "0.3"}})
        self.headers["MCP-Protocol-Version"] = info.get("protocolVersion", VERSION)
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"}, None)

    def call(self, method, params):
        self.next += 1
        answer = self.post({"jsonrpc": "2.0", "id": self.next, "method": method, "params": params}, self.next)
        if "error" in answer:
            raise Problem(f"The MCP server refused this: {str((answer['error'] or {}).get('message'))[:300]}")
        return answer.get("result") or {}

    def post(self, message, wanted):
        request = urllib.request.Request(self.url, json.dumps(message).encode(), self.headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                if response.headers.get("Mcp-Session-Id"):
                    self.headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
                if wanted is None:
                    return {}
                if "text/event-stream" in response.headers.get("Content-Type", ""):
                    return self.stream(response, wanted)
                answer = json.loads(response.read(LIMIT))
        except urllib.error.HTTPError as error:
            text = error.read(600).decode(errors="replace")
            if error.code in (401, 403):
                raise Problem("The MCP server did not accept the key. If it only offers a browser sign-in, connect it in Nod instead.") from None
            raise (Trouble if error.code == 429 or error.code >= 500 else Problem)(f"The MCP server answered {error.code}. {re.sub('<[^>]*>', ' ', text)[:200]}") from None
        except ValueError:
            raise Problem("This address did not answer like an MCP server.") from None
        except OSError as error:
            raise Trouble(f"The MCP server did not answer. {getattr(error, 'reason', error)}") from None
        if not isinstance(answer, dict):
            raise Problem("This address did not answer like an MCP server.")
        return answer

    @staticmethod
    def stream(response, wanted):
        data, size = [], 0
        for raw in response:
            size += len(raw)
            if size > LIMIT:
                raise Problem("The MCP server sent too much.")
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
            elif not line and data:
                message, data = json.loads("\n".join(data) or "{}"), []
                if isinstance(message, dict) and message.get("id") == wanted and ("result" in message or "error" in message):
                    return message
        raise Trouble("The MCP server stopped before it answered.")

    def tools(self):
        found, cursor = [], None
        for _ in range(20):
            page = self.call("tools/list", {"cursor": cursor} if cursor else {})
            found += page.get("tools") or []
            cursor = page.get("nextCursor")
            if not cursor:
                break
        return found

    def use(self, tool, arguments):
        result = self.call("tools/call", {"name": tool, "arguments": arguments})
        if result.get("isError"):
            said = " ".join(c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict))
            raise Problem(f"{tool} did not work: {said[:300]}")
        return result
