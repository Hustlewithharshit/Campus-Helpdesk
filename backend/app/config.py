"""Settings from backend/.env. An environment variable of the same name takes precedence."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, AnyHttpUrl, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).parents[1] / ".env"


class SettingsError(Exception):
    """A setting is missing or wrong. The message never contains a value."""


def _not_a_placeholder(secret: SecretStr) -> SecretStr:
    value = secret.get_secret_value()
    if not value or value.startswith("replace-with"):
        raise ValueError("not filled in")
    return secret


Secret = Annotated[SecretStr, AfterValidator(_not_a_placeholder)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    frappe_url: AnyHttpUrl
    frappe_api_key: Secret
    frappe_api_secret: Secret
    frappe_timeout_seconds: float = Field(default=10, gt=0)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


def load_settings(env_file: Path = ENV_FILE) -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        problems = "; ".join(f"{str(e['loc'][0]).upper()}: {e['msg']}" for e in error.errors())
        raise SettingsError(
            f"Settings are incomplete ({problems}). Check {env_file}, "
            "or run: python3 frappe/configure.py"
        ) from None
