"""A small client for Frappe's REST API, used by configure.py and verify.py.

Standard library only, so both scripts run without installing anything.
"""

import http.cookiejar
import json
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode


class FrappeError(Exception):
    def __init__(self, status: int, kind: str, message: str):
        # Status 0 means the problem was found before Frappe gave an answer.
        super().__init__(f"{status} {kind}: {message}" if status else message)
        self.status = status
        self.kind = kind


class FrappeRest:
    def __init__(self, url: str, token: str | None = None):
        self.url = url.rstrip("/")
        self.token = token
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),  # Frappe is local, never behind a proxy
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )

    def login(self, user: str, password: str) -> None:
        self.request("POST", "/api/method/login", {"usr": user, "pwd": password})

    def request(self, method: str, path: str, body: dict | None = None, params: dict | None = None):
        url = self.url + quote(path)
        if params:
            encoded = {k: v if isinstance(v, str) else json.dumps(v) for k, v in params.items()}
            url += "?" + urlencode(encoded)
        data = None if body is None else json.dumps(body).encode()
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        request = urllib.request.Request(url, data, headers, method=method)  # noqa: S310
        try:
            with self._opener.open(request, timeout=60) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise _frappe_error(error) from None
        except urllib.error.URLError as error:
            raise FrappeError(0, "", f"cannot reach {self.url} ({error.reason})") from None

    def call(self, method: str, /, **arguments):
        """Calls a whitelisted Python method and returns its result."""
        return self.request("POST", f"/api/method/{method}", arguments).get("message")

    def list(self, doctype: str, fields: list[str], filters: list | None = None) -> list[dict]:
        params = {"fields": fields, "filters": filters or [], "limit_page_length": "0"}
        return self.request("GET", f"/api/resource/{doctype}", params=params)["data"]

    def get(self, doctype: str, name: str) -> dict | None:
        try:
            return self.request("GET", f"/api/resource/{doctype}/{name}")["data"]
        except FrappeError as error:
            if error.status == 404:
                return None
            raise

    def create(self, doctype: str, values: dict) -> dict:
        return self.request("POST", f"/api/resource/{doctype}", values)["data"]

    def update(self, doctype: str, name: str, values: dict) -> dict:
        return self.request("PUT", f"/api/resource/{doctype}/{name}", values)["data"]

    def meta(self, doctype: str) -> dict:
        """Returns the DocType as installed on the site, including local customisation."""
        return self.request("GET", f"/api/v2/doctype/{doctype}/meta")["data"]


def _frappe_error(error: urllib.error.HTTPError) -> FrappeError:
    with error:  # Frappe leaves the connection open after an error of its own
        content = error.read()
    try:
        body = json.loads(content)
    except ValueError:
        return FrappeError(error.code, "", error.reason)
    kind = body.get("exc_type") or (body.get("errors") or [{}])[0].get("type", "")
    message = str(body.get("exception") or body.get("message") or error.reason)
    return FrappeError(error.code, kind, message.removeprefix(f"frappe.exceptions.{kind}: "))
