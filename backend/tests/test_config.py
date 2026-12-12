"""Settings checks: the production guard on the JWT secret, and database URL normalisation."""

import pytest

from app.config import DEFAULT_JWT_SECRET, InsecureSettings, Settings, check_production


def test_production_refuses_default_jwt_secret():
    with pytest.raises(InsecureSettings):
        check_production(Settings(env="production", jwt_secret=DEFAULT_JWT_SECRET))


def test_production_refuses_empty_jwt_secret():
    with pytest.raises(InsecureSettings):
        check_production(Settings(env="Production", jwt_secret="  "))


def test_production_accepts_a_real_secret():
    assert check_production(Settings(env="production", jwt_secret="x" * 48)) is None


def test_development_allows_default_secret():
    assert check_production(Settings(env="development", jwt_secret=DEFAULT_JWT_SECRET)) is None


@pytest.mark.parametrize("url, expected", [
    ("postgres://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
    ("postgresql://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ("sqlite:///./carpula.db", "sqlite:///./carpula.db"),
])
def test_database_url_uses_psycopg3(url, expected):
    assert Settings(database_url=url).database_url == expected
