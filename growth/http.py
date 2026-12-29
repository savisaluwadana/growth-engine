"""A small JSON client built on the standard library."""
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

LOCAL = {"localhost", "127.0.0.1", "::1"}


class HttpError(Exception):
    def __init__(self, status, body, url):
        super().__init__(f"{url} answered {status}: {body[:300]}")
        self.status = status
        self.body = body


class Unreachable(OSError):
    pass


def request(method, url, body=None, headers=None, params=None, timeout=60):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data = None if body is None else json.dumps(body).encode()
    text = send(method, url, data, {"Accept": "application/json", "Content-Type": "application/json", **(headers or {})}, timeout)
    return json.loads(text) if text else None


def upload(url, name, kind, data, headers=None, timeout=300):
    """Sends one file as a form and returns the JSON answer."""
    edge = secrets.token_hex(16)
    body = (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: {kind}\r\n\r\n").encode() + data + f"\r\n--{edge}--\r\n".encode()
    return json.loads(send("POST", url, body, {"Content-Type": f"multipart/form-data; boundary={edge}", **(headers or {})}, timeout))


def send(method, url, data=None, headers=None, timeout=60):
    """Sends bytes and returns bytes."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    # Never send local calls through a proxy.
    handlers = [urllib.request.ProxyHandler({})] if urllib.parse.urlsplit(url).hostname in LOCAL else []
    clean = url.split("?")[0]
    try:
        with urllib.request.build_opener(*handlers).open(req, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise HttpError(error.code, error.read().decode(errors="replace"), clean) from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise Unreachable(f"Could not reach {clean}: {getattr(error, 'reason', error)}") from None
