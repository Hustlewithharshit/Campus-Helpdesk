import pytest

from app.config import SettingsError, load_settings

VALID = {
    "FRAPPE_URL": "http://127.0.0.1:8000",
    "FRAPPE_API_KEY": "key",
    "FRAPPE_API_SECRET": "top-secret",
}


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    for name in [*VALID, "FRAPPE_TIMEOUT_SECONDS", "LOG_LEVEL"]:
        monkeypatch.delenv(name, raising=False)

    def write(**changes):
        path = tmp_path / ".env"
        values = {**VALID, **changes}
        path.write_text("".join(f"{k}={v}\n" for k, v in values.items() if v is not None))
        return path

    return write


def test_settings_come_from_the_file(env_file):
    settings = load_settings(env_file(FRAPPE_TIMEOUT_SECONDS="3"))
    assert str(settings.frappe_url) == "http://127.0.0.1:8000/"
    assert settings.frappe_timeout_seconds == 3


def test_an_environment_variable_wins_over_the_file(env_file, monkeypatch):
    monkeypatch.setenv("FRAPPE_TIMEOUT_SECONDS", "7")
    assert load_settings(env_file()).frappe_timeout_seconds == 7


@pytest.mark.parametrize(
    "changes",
    [
        {"FRAPPE_URL": None},
        {"FRAPPE_URL": "not a url"},
        {"FRAPPE_API_KEY": None},
        {"FRAPPE_API_SECRET": ""},
        {"FRAPPE_API_KEY": "replace-with-api-key"},
        {"FRAPPE_TIMEOUT_SECONDS": "0"},
        {"LOG_LEVEL": "LOUD"},
    ],
)
def test_a_wrong_setting_is_named_without_showing_the_secret(env_file, changes):
    with pytest.raises(SettingsError) as error:
        load_settings(env_file(**changes))
    assert next(iter(changes)) in str(error.value)
    assert "top-secret" not in str(error.value)


def test_the_secret_does_not_appear_when_settings_are_printed(env_file):
    assert "top-secret" not in repr(load_settings(env_file()))
