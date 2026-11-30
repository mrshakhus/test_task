# =========================
# Builder
# =========================

FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=0 \
    UV_NO_CACHE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv

# Копируем uv из официального образа
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

WORKDIR /build

# Копируем только файлы зависимостей
COPY pyproject.toml uv.lock ./

# Устанавливаем production-зависимости
RUN uv sync --locked --no-dev --no-install-project


# =========================
# Runtime
# =========================

FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Создаём пользователя
RUN useradd \
    --create-home \
    --uid 1000 \
    --shell /usr/sbin/nologin \
    app

WORKDIR /code

# Переносим окружение с зависимостями
COPY --from=builder /opt/venv /opt/venv

# Копируем приложение
COPY --chown=app:app app /code/app

USER app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
