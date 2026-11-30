import os

import pytest
from pydantic import SecretStr

from app.config.base import Settings


@pytest.fixture(autouse=True)
def isolated_database_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Убирает настройки БД только на время unit-теста, затем pytest восстанавливает их."""
    for name in tuple(os.environ):
        if name.upper().startswith("POSTGRES_"):
            monkeypatch.delenv(name)


@pytest.fixture
def synthetic_settings() -> Settings:
    return Settings(
        postgres_host="database.example.invalid",
        postgres_port=15432,
        postgres_user="synthetic_user",
        postgres_password=SecretStr("synthetic-password@:/"),
        postgres_db="synthetic_database",
    )
