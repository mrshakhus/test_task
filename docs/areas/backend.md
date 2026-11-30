# Инфраструктура backend

## Назначение

Каркас FastAPI с проверяемой конфигурацией, асинхронными ресурсами PostgreSQL,
средой Alembic и Docker Compose. Бизнес-endpoint и прикладных моделей нет;
для проверки миграций есть тестовая таблица `test_records`.

## Расположение (Location)

- [main.py](../../backend/app/main.py) — фабрика `create_app`, lifespan и `app`.
- [api/health/router.py](../../backend/app/api/health/router.py),
  [schemas.py](../../backend/app/api/health/schemas.py),
  [service.py](../../backend/app/api/health/service.py) — служебные проверки здоровья.
- [config/base.py](../../backend/app/config/base.py) — `Settings`, `load_settings`, URL БД.
- [.env.example](../../backend/.env.example) — имена обязательных настроек без секретов.
- [db/base.py](../../backend/app/db/base.py) — единый Base, mixins ID и timestamps.
- [db/session.py](../../backend/app/db/session.py) — `Database`, engine, sessionmaker и dependency.
- [models/__init__.py](../../backend/app/db/models/__init__.py) — место регистрации новых моделей.
- [models/test_record.py](../../backend/app/db/models/test_record.py) — модель `TestRecord`.
- [alembic.ini](../../backend/app/alembic.ini), [env.py](../../backend/app/alembic/env.py),
  [versions/](../../backend/app/alembic/versions/) — настройки, среда и история миграций.
- [Dockerfile](../../backend/Dockerfile), [docker-compose.yml](../../backend/docker-compose.yml),
  [pyproject.toml](../../backend/pyproject.toml), [uv.lock](../../backend/uv.lock) — окружение.
- [test_application.py](../../backend/tests/unit/test_application.py),
  [test_health.py](../../backend/tests/unit/test_health.py),
  [test_database_url.py](../../backend/tests/unit/test_database_url.py),
  [conftest.py](../../backend/tests/unit/conftest.py) — unit-тесты и синтетические настройки.

## Контракты и инварианты

### API и конфигурация

- Entrypoint — `app.main:app`, title — `Example Project API`. Роутер `/api`
  содержит только служебные health-endpoint; бизнес-endpoint отсутствуют.
  Стандартная документация FastAPI остаётся доступной.
- Импорты `main.py`, конфигурации и сессий не читают dotenv и не создают engine.
  `create_app()` загружает настройки только при входе в lifespan.
- `Settings` требует непустые `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`,
  `POSTGRES_DB`. Пароль — `SecretStr`, входные значения скрыты в ошибках валидации.
- `POSTGRES_PORT` — целое от `1` до `65535`, default `5432`, если переменная отсутствует.
  Пустое значение недопустимо; host не должен содержать порт.
- `load_settings()` явно читает `backend/.env`; окружение имеет приоритет,
  `os.environ` не меняется. В Compose настройки передаются через `env_file`.
- URL собирается через SQLAlchemy `URL.create`, а не конкатенацией строк.
- Для изолированного запуска передают `create_app(Settings(...))` со всеми пятью
  полями БД: пропущенные значения `Settings` может получить из окружения.

### Общие поля и сессии

- Один `Base.metadata`; новые модели регистрируются в `models/__init__.py`.
- `UUIDMixin` генерирует UUID в Python при вставке через SQLAlchemy;
  `AutoincrementIDMixin` предоставляет альтернативный числовой PK.
- `TimestampMixin` хранит timezone-aware `created_at`/`updated_at` с server default `now()`.
  `onupdate=func.now()` — поведение SQLAlchemy, не триггер для внешних UPDATE.
- Engine: `pool_size=5`, `max_overflow=10`, `pool_timeout=60`, `pool_pre_ping=True`.
  У sessionmaker задано `expire_on_commit=False`.
- Каждое приложение владеет собственными ресурсами в `app.state.settings` и
  `app.state.database`. Lifespan очищает state и вызывает `engine.dispose()` при выходе,
  в том числе с исключением. Создание engine не проверяет доступность PostgreSQL.
- `get_async_session` выдаёт и закрывает сессию текущего приложения, но не делает commit.
  Транзакцией владеет будущая бизнес-операция; без lifespan dependency выдаёт ошибку.

### Health checks

- `GET /api/health/live` → `200 {"status":"ok"}`, без обращения к БД.
- `GET /api/health/ready` выполняет `SELECT 1` через сессию приложения:
  успех → `200 {"status":"ok"}`, ошибка SQLAlchemy, подключения или таймаут →
  `503 {"status":"unavailable"}`. Внутренние детали не включаются в ответ.
- На ожидание SQL-запроса, включая получение соединения, отведено 2 секунды;
  закрытие сессии выполняется dependency отдельно. Отмена запроса не подавляется.
  Проверка не делает commit, не меняет данные и не проверяет схему или миграции.
- Docker healthcheck API не настроен; health-endpoint вызываются явно.
  Healthcheck PostgreSQL в Compose сохранён для порядка запуска сервисов.

### Миграции

- Alembic импортирует пакет моделей и использует `Base.metadata`.
- Начальная revision [ddc6d0ee631e](../../backend/app/alembic/versions/ddc6d0ee631e_add_test_records_table.py)
  (`down_revision=None`) создаёт тестовую таблицу `test_records`.
  Единственное поле `id` — непустой автоинкрементный Integer, первичный ключ,
  унаследованный моделью `TestRecord` от `AutoincrementIDMixin`.
  `downgrade` удаляет таблицу вместе с её данными. API для неё нет.
  Наличие revision в репозитории не подтверждает её применение к БД.
- Обычный запуск явно вызывает `load_settings()`. Online-режим использует async engine
  с `NullPool`, сравнение типов включено.
- Через `Config.attributes["connection"]` можно передать синхронный SQLAlchemy Connection:
  рабочий dotenv тогда не читается, новое соединение не создаётся. Неверный тип — ошибка.
  Владение внешним соединением и транзакцией остаётся у вызывающего кода.
- Новая схема создаётся миграциями, не `create_all()` при запуске API.
  Генерация revision, применение и откат требуют разрешений по
  [инструкциям агенту](../../AGENTS.md#безопасность-и-данные).
- Существующая БД из другого проекта не совместима с пустой историей автоматически.
  Не переносить её данные и не исправлять историю через `stamp` без отдельного решения.

## Настройка и запуск

Рабочая директория команд — `backend/`. Нужны Python 3.12, uv и для контейнерного
запуска Docker Compose. Скопировать `.env.example` в новый локальный `.env`, не
перезаписывая существующий; задать собственные имя БД, роль и пароль.

- Для Compose: `POSTGRES_HOST=postgres_db`, `POSTGRES_PORT=5432`.
- Для Python из Ubuntu/WSL с контейнерной БД: host `127.0.0.1`, port `5011`.
  Конфигурации контейнерного и локального запуска нельзя смешивать.
- Первичная установка зависимостей: `uv sync --locked`. Она устанавливает пакеты;
  агент не выполняет её без согласования. В готовом окружении проверки используют `--no-sync`.
- После подготовки окружения локальный запуск: `uv run --no-sync uvicorn app.main:app --reload`.
  Запускает сервер на `127.0.0.1:8000`, читает рабочую конфигурацию в lifespan,
  миграции не применяет. Готовность БД этим запуском не подтверждается.
- Compose-проект — `example-project`, сеть — `backend_network` с project-префиксом.
  В Compose заданы фиксированные `container_name`; при создании следующего проекта
  нужно изменить или убрать их и сменить `name` либо указать уникальный `--project-name`.
- API публикуется на `127.0.0.1:8011`, PostgreSQL 16 — на `127.0.0.1:5011`.
  Внутри сети порты остаются `8000` и `5432`. Для одновременных копий нужны разные host-порты.
- `docker compose up -d --build` собирает образы и запускает API, PostgreSQL и migrator.
  **Команда создаёт ресурсы, запускает `upgrade head` и может менять БД**;
  агенту нужно отдельное разрешение. Проверяется успешный migrator и работа API,
  а не только код возврата detached-запуска.
- API ждёт healthy PostgreSQL и успешный migrator. Healthcheck проверяет готовность
  PostgreSQL, не соответствие прикладной схемы. Образ использует Python 3.12 и uv,
  production-зависимости и пользователя не root.
- Исходники смонтированы из `./app`, reload в контейнере не включён.
  Данные находятся в `./data/db`; очистка и перенос данных не входят в запуск каркаса.

Приведённые команды запуска — инструкции, не подтверждение их выполнения.

## Проверки и ограничения

- Общие команды и критерии — в [корневом DoD](../../AGENTS.md#definition-of-done).
- Unit-тесты проверяют отложенную инициализацию, выбор настроек, освобождение ресурсов,
  независимость приложений, title API, отсутствие бизнес-endpoint и сборку URL.
- Используются синтетические настройки и подмены границ. Общий pytest не требует
  реальной БД, Docker или чтения рабочего `.env`; это не подтверждение интеграции с PostgreSQL.
- Health-тесты проверяют HTTP-ответы с подменой сессии, отсутствие SQL для `live`,
  ошибки подключения, таймаут и распространение отмены. Реальное выполнение `SELECT 1`
  в PostgreSQL требует отдельной согласованной проверки.
- Отдельной тестовой БД и интеграционных тестов нет. При добавлении работы с хранением
  их среда, изоляция и разрешения согласуются по [testing](../../.agents/rules/testing.md).
- Для целевого unit-покрытия health-модуля из `backend/`:
  `uv run --no-sync pytest tests/unit/test_health.py --cov=app.api.health --cov-branch --cov-report=term-missing --cov-fail-under=100`.
  Этот прогон измеряет только `app.api.health`, не всё приложение и не реальную интеграцию с БД.

## Сигналы обновления (BreakageSignals)

- Изменились entrypoint, title, роутеры, зависимости, Python или Docker-запуск.
- Изменились настройки, порты, сеть, mounts или поведение migrator.
- Изменились health-маршруты, ответы, таймаут или настройка healthcheck в Compose.
- Изменились фабрика, lifespan, владение engine/сессией/транзакцией или загрузка настроек.
- Появились модели, revision, API-операции, внешние интеграции или новые уровни тестирования.
