# VR-Travel

Учебная платформа виртуальных путешествий по Мангистау. Django обслуживает каталог, личный кабинет, кабинет гида и REST API. PostgreSQL хранит данные, Redis кэширует каталог и передаёт задачи воркеру Celery.

## Запуск в Docker

Нужен запущенный Docker Engine с Docker Compose v2. Из папки проекта выполните:

```bash
docker compose up --build
```

Откройте [главное меню](http://localhost:8000/). Пункт «Фреймворк Джанго» ведёт в [каталог](http://localhost:8000/tours/). Доступны [Browsable API](http://localhost:8000/api/) и [административная панель](http://localhost:8000/admin/).

```bash
docker compose config --quiet
docker compose ps
docker compose logs --tail=25 web
docker compose logs --tail=25 worker
docker compose down
```

Обычная остановка сохраняет именованные тома базы, Redis и загруженных изображений. Первый запуск применяет миграции и заполняет пустую базу. Параметры локальной демонстрации можно переопределить через копию `.env.example` с именем `.env`.

### Учебные аккаунты

Все четыре аккаунта используют публичный учебный пароль `VR-Study-2026!`. Они создаются только в режиме `DEMO_MODE=True`.

| Имя | Права |
|---|---|
| `tourist1` | Бронирования и отзывы |
| `tourist2` | Независимый аккаунт для проверки прав |
| `vrguide` | Создание туров и управление своими турами |
| `vradmin` | Django Admin, редактирование любых туров |

Шеркала, Бозжыра и Тузбаир имеют по две учебные сферические иллюстрации. Файлы панорам и Pannellum 2.5.7 поставляются с проектом. Figma и внешние зависимости исходной демонстрации стартапа могут требовать интернет.

## Запуск без Docker

Подготовьте Python 3.12, работающий PostgreSQL 16 с пустой базой `vr_travel` и Redis 7. Пользователю БД потребуются права на основную базу, для тестов также право `CREATEDB`. Пример для PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Укажите учётные данные PostgreSQL и адреса сервисов в `.env`. Затем запустите:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_vr_data --if-empty
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Во втором терминале PowerShell:

```powershell
.\.venv\Scripts\python.exe -m celery -A config worker --loglevel=INFO --pool=solo
```

Linux/macOS используют `.venv/bin/python`. Локальный SQLite и LocMemCache доступны через `USE_SQLITE=True` и `USE_LOCAL_CACHE=True` в режиме демонстрации для проверок без инфраструктуры. Для демонстрации бронирования всё равно требуется Redis и воркер.

## Как работает бронирование

Сервер присваивает владельца из сессии или токена и записывает бронь как `PENDING`. После коммита задача публикуется в Redis DB 1. Воркер блокирует строку, генерирует случайный уникальный код и подтверждает бронь. Веб-страница периодически проверяет статус. Console email backend выводит учебное письмо в журнал воркера. SMTP настраивается через `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` и `DEFAULT_FROM_EMAIL`.

При кратковременной ошибке SMTP Celery повторяет задачу. Если брокер был недоступен в момент регистрации задачи либо попытки уведомления исчерпаны, после восстановления сервиса выполните:

```bash
docker compose exec web python manage.py requeue_vr_bookings
```

Генерация кода идемпотентна. При неоднозначном сбое SMTP между приёмом письма и фиксацией статуса возможна повторная доставка того же кода.

## REST API

| Метод и маршрут | Назначение |
|---|---|
| `POST /api/auth/token/` | Обмен логина и пароля на токен |
| `GET /api/destinations/` | Локации с координатами |
| `GET /api/tours/` | Каталог с пагинацией и фильтрами `q`, `tag`, `destination` |
| `POST /api/tours/` | Создание тура гидом или администратором |
| `GET /api/tours/<id>/` | Данные тура, сцены и отзывы |
| `PATCH, DELETE /api/tours/<id>/` | Изменение или удаление автором или администратором |
| `GET /api/tours/<id>/scenes/` | Панорамы, порядок сцен и точки перехода |
| `GET, POST /api/bookings/` | Собственные бронирования, создание сеанса |
| `GET /api/bookings/<id>/` | Статус и VR-код своего бронирования |
| `POST /api/bookings/<id>/cancel/` | Отмена своего бронирования |

Токен передаётся в заголовке `Authorization: Token <token>`. Для создания брони передайте `tour` и будущий `scheduled_at` в ISO 8601 со смещением часового пояса. Для работы в Browsable API можно войти через `/api-auth/login/`.

## Тесты и проверка

```bash
ruff check .
python manage.py makemigrations --check --dry-run
python manage.py test
coverage run manage.py test
coverage report --fail-under=70
coverage html
python manage.py benchmark_vr_catalog
```

`benchmark_vr_catalog` измеряет SQL для одинаковых карточек до и после оптимизации и для полного HTTP-ответа каталога. Веб- и API-тесты используют тестовую базу. Большинство кэш-тестов используют LocMemCache, фоновые задачи проверяются прямым вызовом отдельно от интеграционного прогона с Redis и воркером.

## Настройки для развёртывания

Задайте `DEMO_MODE=False`, `DEBUG=False`, `DEMO_SEED=False`, случайный `SECRET_KEY`, параметры PostgreSQL, корректные хосты и доверенные HTTPS-источники. Проверьте профиль командой `python manage.py check --deploy --fail-level WARNING`. Подавайте запросы через TLS-прокси, а пользовательские файлы раздавайте на выделенном домене или через отдельное медиахранилище. Флаг `TRUST_PROXY_SSL_HEADER` включается только за доверенным прокси, который перезаписывает заголовок `X-Forwarded-Proto`. Compose в репозитории рассчитан на локальную демонстрацию.

## GitHub Actions

Workflow проверяет Ruff, миграции, тесты, порог Coverage и сборку Docker. Чтобы запустить его, добавьте проект в разрешённый GitHub-репозиторий, отправьте коммит в `main` или `dev` либо откройте PR в одну из этих веток. После первого успешного запуска настройте protection rule для `main` с обязательной проверкой `checks`. Методичка, план и презентация хранятся в `docs/source/` локально. Правила Git исключают эти файлы до подтверждения права на публикацию. Исходный прототип сохранён отдельно в `legacy/index.html`.

См. [сценарий защиты](docs/DEFENSE_GUIDE.md), [отчёт проверок](docs/IMPLEMENTATION_REPORT.md), [ER-диаграмму](docs/ER_DIAGRAM.md) и [чек-лист](docs/REQUIREMENTS_CHECKLIST.md).
