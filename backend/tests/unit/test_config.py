import pytest
from pydantic import ValidationError

from app.core.config import Settings

VALID = {
    "database_url": "postgresql+psycopg://user:pass@localhost:5432/db",
    "jwt_secret": "a-long-enough-secret-for-testing-0123456789",
}
ENV_NAMES = (
    "APP_ENV",
    "LOG_LEVEL",
    "ALLOWED_ORIGINS",
    "DATABASE_URL",
    "TEST_DATABASE_URL",
    "JWT_SECRET",
    "COOKIE_SECURE",
    "JWT_EXPIRY_MINUTES",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent of the developer's real environment and .env file."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **{**VALID, **values})  # type: ignore[arg-type]


def test_missing_app_env_is_rejected() -> None:
    with pytest.raises(ValidationError, match="app_env"):
        make()


def test_invalid_app_env_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(app_env="staging")


@pytest.mark.parametrize("missing", ["database_url", "jwt_secret"])
def test_required_secrets_cannot_be_left_out(missing: str) -> None:
    values = {key: value for key, value in VALID.items() if key != missing}
    with pytest.raises(ValidationError, match=missing):
        Settings(_env_file=None, app_env="development", **values)  # type: ignore[arg-type]


def test_defaults_apply() -> None:
    settings = make(app_env="development")
    assert settings.log_level == "INFO"
    assert settings.allowed_origins == ["http://localhost:5173"]
    assert settings.jwt_expiry_minutes == 60
    assert settings.cookie_secure is False


def test_values_come_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://a.example, http://b.example")
    monkeypatch.setenv("DATABASE_URL", VALID["database_url"])
    monkeypatch.setenv("JWT_SECRET", VALID["jwt_secret"])
    settings = Settings(_env_file=None)
    assert settings.app_env == "test"
    assert settings.log_level == "DEBUG"
    assert settings.allowed_origins == ["http://a.example", "http://b.example"]


def test_a_short_jwt_secret_is_rejected() -> None:
    with pytest.raises(ValidationError, match="jwt_secret"):
        make(app_env="development", jwt_secret="too-short")


def test_database_url_must_use_the_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+psycopg"):
        make(app_env="development", database_url="postgresql://user@localhost/db")


def test_secret_is_hidden_when_settings_are_printed() -> None:
    assert VALID["jwt_secret"] not in repr(make(app_env="development"))


class TestProductionRules:
    production = {
        "app_env": "production",
        "cookie_secure": True,
        "allowed_origins": ["https://a.example"],
    }

    def test_valid_production_settings(self) -> None:
        assert make(**self.production).app_env == "production"

    def test_wildcard_origin_rejected(self) -> None:
        with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
            make(**{**self.production, "allowed_origins": ["*"]})

    def test_insecure_cookies_rejected(self) -> None:
        with pytest.raises(ValidationError, match="COOKIE_SECURE"):
            make(**{**self.production, "cookie_secure": False})

    def test_placeholder_secret_rejected(self) -> None:
        with pytest.raises(ValidationError, match="placeholder"):
            make(
                **{**self.production, "jwt_secret": "replace-with-a-long-random-string-0123456789"}
            )

    def test_wildcard_origin_allowed_in_development(self) -> None:
        assert make(app_env="development", allowed_origins=["*"]).allowed_origins == ["*"]


def test_blank_optional_settings_count_as_not_set() -> None:
    settings = make(app_env="development", test_database_url="", sarvam_api_key="  ")
    assert settings.test_database_url is None and settings.sarvam_api_key is None
