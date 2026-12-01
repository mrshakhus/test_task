from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Проверяемые настройки БД; dotenv читается только явным загрузчиком."""

    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    postgres_user: str = Field(min_length=1)
    postgres_password: SecretStr = Field(min_length=1)
    postgres_host: str = Field(min_length=1)
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = Field(min_length=1)
    ooobs_api_token: SecretStr | None = Field(default=None, min_length=1)

    @property
    def database_url(self) -> URL:
        """Строит asyncpg URL, передавая адрес хоста и порт отдельно."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


class _RuntimeSettings(Settings):
    """Рабочая конфигурация dotenv; чтение отложено до загрузки настроек."""

    model_config = SettingsConfigDict(env_file=Path(__file__).parents[2] / ".env")


def load_settings() -> Settings:
    """Читает backend/.env и окружение, не изменяя os.environ.

    Переменные окружения имеют приоритет. Тесты должны передавать полный
    набор значений в Settings и не вызывать этот рабочий загрузчик.
    """
    return _RuntimeSettings.model_validate({})
