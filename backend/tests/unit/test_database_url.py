from app.config.base import Settings


def test_database_url_maps_settings_and_unwraps_secret(synthetic_settings: Settings) -> None:
    url = synthetic_settings.database_url

    assert url.drivername == "postgresql+asyncpg"
    assert url.username == synthetic_settings.postgres_user
    assert url.password == synthetic_settings.postgres_password.get_secret_value()
    assert url.host == synthetic_settings.postgres_host
    assert url.port == synthetic_settings.postgres_port
    assert url.database == synthetic_settings.postgres_db
