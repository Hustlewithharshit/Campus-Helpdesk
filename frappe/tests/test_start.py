"""start.sh must explain itself when programs of an earlier Frappe still use its ports."""

import os
import re
import subprocess
from pathlib import Path

import pytest

FRAPPE = Path(__file__).resolve().parents[1]
LISTENING = "LISTEN 0      511        127.0.0.1:{}       0.0.0.0:*"


@pytest.fixture
def start(tmp_path):
    """Runs start.sh in an empty installation, in which stand-ins replace ss, sudo and bench."""
    commands = tmp_path / "bench-cli" / "bin"  # start.sh looks here first
    commands.mkdir(parents=True)
    (tmp_path / "frappe-bench").mkdir()

    def run(*ports: int) -> subprocess.CompletedProcess:
        lines = "\n".join(LISTENING.format(port) for port in ports)
        for name, script in {
            "ss": f"cat <<'END'\n{lines}\nEND",
            "sudo": "exit 0",
            "bench": 'echo "bench $1"',
        }.items():
            (commands / name).write_text(f"#!/bin/sh\n{script}\n")
            (commands / name).chmod(0o755)
        return subprocess.run(  # noqa: S603
            ["bash", str(FRAPPE / "start.sh")],  # noqa: S607
            capture_output=True,
            text=True,
            env={**os.environ, "CAMPUS_HOME": str(tmp_path)},
            timeout=30,
        )

    return run


# 3306 is the database, 5173 and 8001 belong to the interface and the Python API.
@pytest.mark.parametrize("ports", [(), (3306, 5173, 8001), (18000, 80000)])
def test_frappe_starts_when_its_ports_are_free(start, ports):
    result = start(*ports)
    assert result.returncode == 0, result.stderr
    assert "bench start" in result.stdout


@pytest.mark.parametrize("ports", [(11000, 13000), (8000,), (9000,), (8000, 9000, 11000, 13000)])
def test_used_ports_are_named_with_a_way_out_and_nothing_is_started(start, ports):
    result = start(3306, *ports)
    assert result.returncode == 1
    assert "bench start" not in result.stdout
    assert f"port {', '.join(map(str, ports))}," in result.stderr
    assert "pkill -f" in result.stderr


def test_the_suggested_command_stops_frappe_and_nothing_else(start):
    pattern = re.search(r"pkill -f '([^']+)'", start(8000).stderr)[1]
    home = "/home/asha/frappe/frappe-bench"
    for command in (
        "redis-server 127.0.0.1:11000",
        "redis-server 127.0.0.1:13000",
        f"{home}/env/bin/python -m frappe.utils.bench_helper frappe serve --port 8000",
        f"{home}/env/bin/python -m frappe.utils.bench_helper frappe worker",
        "/home/asha/frappe/node/node_modules/.bin/node apps/frappe/socketio.js",
    ):
        assert re.search(pattern, command), command
    for command in (
        "redis-server 127.0.0.1:6379",
        "/usr/sbin/mariadbd",
        "backend/.venv/bin/python backend/.venv/bin/uvicorn app.main:app --port 8001",
        "node frontend/node_modules/.bin/vite",
        "code /home/asha/campus-helpdesk/frappe/start.sh",
    ):
        assert not re.search(pattern, command), command


def test_the_readme_gives_the_same_command(start):
    command = re.search(r"pkill -f '[^']+'", start(8000).stderr)[0]
    assert command in (FRAPPE.parent / "README.md").read_text()
