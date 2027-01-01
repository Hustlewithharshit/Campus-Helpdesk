#!/usr/bin/env python3
"""Loads fictional sample tickets. Safe to run again: it only adds what is missing.

    python3 scripts/load_sample_data.py

Every ticket goes through the running Python API, exactly as if someone had typed it in, so its
history in Frappe is real. All times are those of the moment of loading. Needs nothing installed.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

SAMPLES = Path(__file__).with_name("sample_tickets.json")
WORKFLOW = ["Open", "In Progress", "Resolved"]

# Sends a request and returns the status code and the decoded answer.
Call = Callable[[str, str, dict | None], tuple[int, Any]]


class LoadError(Exception):
    pass


NOT_THE_API = "What answers there is not the Python API. Check the address."


def read_samples() -> list[dict]:
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


def load(call: Call, samples: list[dict]) -> tuple[int, int]:
    """Returns how many tickets were added and how many were already there."""
    known = _existing(call)
    added = 0
    for sample in samples:
        ticket = known.get(_key(sample))
        if ticket is None:
            new = {k: sample[k] for k in ("title", "description", "category", "requester_email")}
            ticket = _send(call, "POST", "/api/tickets", new)
            added += 1
        _advance(call, ticket, sample)
    return added, len(samples) - added


def _advance(call: Call, ticket: dict, sample: dict) -> None:
    """Takes a ticket to its status. One that is already further, or closed, is left alone."""
    if ticket["status"] not in WORKFLOW:
        return
    done = WORKFLOW.index(ticket["status"]) + 1
    for status in WORKFLOW[done : WORKFLOW.index(sample["status"]) + 1]:
        change = {"status": status}
        if status == "Resolved":
            change["resolution_note"] = sample["resolution_note"]
        _send(call, "PATCH", f"/api/tickets/{ticket['id']}/status", change)


def _existing(call: Call) -> dict[tuple, dict]:
    return {_key(ticket): ticket for ticket in _send(call, "GET", "/api/tickets", expect=list)}


def _key(ticket: dict) -> tuple:
    return ticket["title"], ticket["requester_email"]


def _send(call: Call, method: str, path: str, body: dict | None = None, expect: type = dict) -> Any:
    status, answer = call(method, path, body)
    if status < 400 and isinstance(answer, expect):
        return answer
    if status < 400 or "error" not in answer:
        raise LoadError(NOT_THE_API)
    error = answer["error"]
    fields = "".join(f"\n  {name}: {text}" for name, text in error["fields"].items())
    raise LoadError(f"{method} {path}: {error['message']}{fields}")


def _over_http(address: str) -> Call:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # always this computer

    def call(method: str, path: str, body: dict | None = None) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
        request = urllib.request.Request(address + path, data, headers, method=method)  # noqa: S310
        try:
            with opener.open(request, timeout=60) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            try:
                return error.code, json.load(error)
            except ValueError:
                raise LoadError(NOT_THE_API) from None
        except (OSError, ValueError) as error:
            raise LoadError(
                f"No usable answer from {address}. Is the API running? {error}"
            ) from None

    return call


def main() -> int:
    parser = argparse.ArgumentParser(description="Loads fictional sample tickets.")
    parser.add_argument("--api", default="http://127.0.0.1:8001", help="address of the Python API")
    address = parser.parse_args().api.rstrip("/")
    try:
        added, existing = load(_over_http(address), read_samples())
    except LoadError as error:
        print(f"ERROR: {error}\nNothing is lost. Run this again to continue.", file=sys.stderr)
        return 1
    print(f"{added} tickets added, {existing} were already there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
