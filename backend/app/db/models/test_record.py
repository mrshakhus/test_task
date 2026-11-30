from app.db.base import AutoincrementIDMixin, Base


class TestRecord(AutoincrementIDMixin, Base):
    """Тестовая таблица для ручной проверки генерации и применения миграций Alembic."""

    __tablename__ = "test_records"
