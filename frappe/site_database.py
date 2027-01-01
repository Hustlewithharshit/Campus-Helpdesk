"""Looks directly into the site's database. For tests and demonstrations only.

The application never does this. Here it serves as a witness that depends neither on our API nor on
Frappe's, and it can make the database refuse a write to see what happens then.
"""

import json
import os
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple


class Stored(NamedTuple):
    status: str | None  # None if there is no such ticket
    note: str | None
    changes: list[tuple[str, str]]  # old and new status, oldest first


class SiteDatabase:
    def __init__(self):
        home = Path(os.environ.get("CAMPUS_HOME", Path.home() / "frappe"))
        site = os.environ.get("FRAPPE_SITE", "helpdesk.localhost")
        path = home / "frappe-bench" / "sites" / site / "site_config.json"
        config = json.loads(path.read_text())
        name = config["db_name"]
        user, host = config.get("db_user", name), config.get("db_host", "127.0.0.1")
        self._command = ["mariadb", f"--user={user}", f"--host={host}", "--batch", "--raw"]
        self._command += ["--skip-column-names", name]
        self._environment = {**os.environ, "MYSQL_PWD": config["db_password"]}

    def run(self, sql: str) -> list[list[str]]:
        done = subprocess.run(  # noqa: S603
            self._command,
            input=sql,
            capture_output=True,
            text=True,
            env=self._environment,
            timeout=30,
        )
        if done.returncode:
            raise RuntimeError(done.stderr)
        return [line.split("\t") for line in done.stdout.splitlines()]

    def ticket(self, ticket_id: str) -> Stored:
        rows = self.run(
            "SELECT status, IFNULL(resolution_details, '') FROM `tabHD Ticket` "  # noqa: S608
            f"WHERE name = '{ticket_id}'"
        )
        versions = self.run(
            "SELECT data FROM tabVersion WHERE ref_doctype = 'HD Ticket' "  # noqa: S608
            f"AND docname = '{ticket_id}' ORDER BY creation"
        )
        changes = [
            (old, new)
            for (data,) in versions
            for field, old, new in json.loads(data).get("changed", [])
            if field == "status"
        ]
        status, note = rows[0] if rows else (None, "")
        return Stored(status, note or None, changes)

    @contextmanager
    def fault(self, table: str, event: str, seconds: int = 60) -> Iterator[None]:
        """While the block runs, the database refuses this kind of write. Event: INSERT, UPDATE.

        The refusal ends after some seconds in any case. If the program is killed inside the block,
        nobody removes the trigger, and Frappe could never save a ticket again.
        """
        end = int(time.time()) + seconds
        self.run(
            f"""DELIMITER //
            CREATE OR REPLACE TRIGGER campus_test_fault BEFORE {event} ON `{table}` FOR EACH ROW
            IF UNIX_TIMESTAMP() < {end} THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'fault injected by a test';
            END IF //"""
        )
        try:
            yield
        finally:
            self.run("DROP TRIGGER IF EXISTS campus_test_fault;")
