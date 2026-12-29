"""A small JSON client built on the standard library."""
import json
import urllib.error
import urllib.parse
import urllib.request

LOCAL = {"localhost", "127.0.0.1", "::1"}


class HttpError(Exception):
    def __init__(self, status, body, url):
        super().__init__(f"{url} answered {status}: {body[:300]}")
        self.status = status
        self.body = body


class Unreachable(Exception):
    pass


def request(method, url, body=None, headers=None, params=None, timeout=60):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json", "Content-Type": "application/json", **(headers or {})})
    # Never send local calls through a proxy.
    handlers = [urllib.request.ProxyHandler({})] if urllib.parse.urlsplit(url).hostname in LOCAL else []
    clean = url.split("?")[0]
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as response:
            text = response.read().decode()
    except urllib.error.HTTPError as error:
        raise HttpError(error.code, error.read().decode(errors="replace"), clean) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise Unreachable(f"Could not reach {clean}: {getattr(error, 'reason', error)}") from None
    return json.loads(text) if text else None
