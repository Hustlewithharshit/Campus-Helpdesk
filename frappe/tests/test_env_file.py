"""backend/.env holds the Frappe key, so writing it must be careful."""

import stat

import pytest

from env_file import read_env, write_env

EXAMPLE = (
    "# Private access\nFRAPPE_URL=http://127.0.0.1:8000\nFRAPPE_API_KEY=replace-with-api-key\n"
)


@pytest.fixture
def files(tmp_path):
    example = tmp_path / ".env.example"
    example.write_text(EXAMPLE)
    return tmp_path / ".env", example


def test_a_missing_file_reads_as_empty(files):
    env, _ = files
    assert read_env(env) == {}


def test_a_new_file_starts_from_the_example(files):
    env, example = files
    write_env(env, example, {"FRAPPE_API_KEY": "abc"})
    assert env.read_text() == EXAMPLE.replace("replace-with-api-key", "abc")


def test_other_settings_and_comments_are_kept(files):
    env, example = files
    env.write_text("# my note\nFRAPPE_URL=http://10.0.0.5:8000\nFRAPPE_API_KEY=old\n")
    write_env(env, example, {"FRAPPE_API_KEY": "new"})
    assert env.read_text() == "# my note\nFRAPPE_URL=http://10.0.0.5:8000\nFRAPPE_API_KEY=new\n"


def test_a_setting_that_is_not_in_the_file_is_added(files):
    env, example = files
    env.write_text("FRAPPE_URL=http://127.0.0.1:8000")
    write_env(env, example, {"FRAPPE_API_KEY": "new"})
    assert read_env(env) == {"FRAPPE_URL": "http://127.0.0.1:8000", "FRAPPE_API_KEY": "new"}


def test_only_the_owner_can_read_the_file(files):
    env, example = files
    env.write_text("FRAPPE_API_KEY=old\n")
    env.chmod(0o644)
    write_env(env, example, {"FRAPPE_API_KEY": "new"})
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
