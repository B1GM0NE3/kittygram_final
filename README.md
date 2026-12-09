# Kittygram — контейнеризация и CI/CD

Проект Kittygram в Docker-контейнерах: Django REST API + PostgreSQL 13,
собранный React-фронтенд и Nginx-gateway. При пуше в `main` GitHub Actions
проверяет код бэкенда через **ruff**, запускает тесты бэкенда (на PostgreSQL 13)
и фронтенда, собирает и публикует образы на Docker Hub, затем отправляет
уведомление об успехе в Telegram.

## Архитектура

```text
Браузер ──HTTPS──> Nginx на сервере (Taski и Kittygram на одном IP)
                        │
                        ├── taski.<домен>       ──> gateway Taski (порт Taski)
                        └── kittygram.<домен>   ──> 127.0.0.1:9000
                                                        │
                                           gateway (kittygram_gateway)
                                             ├── /              ──> volume static (SPA)
                                             ├── /static/...    ──> volume static (React + админка)
                                             ├── /media/...     ──> volume media
                                             ├── /api/...       ──> backend:8000 (Gunicorn)
                                             └── /admin/...     ──> backend:8000 (Gunicorn)
                                                                      │
                                                                 db:5432 (postgres:13)
                                                                 volume pg_data
```

| Контейнер | Образ (локально / Docker Hub) | Volumes | Назначение |
| --- | --- | --- | --- |
| `db` | `postgres:13` | `pg_data` → `/var/lib/postgresql/data` | База данных |
| `backend` | `kittygram_backend` / `<login>/kittygram_backend` | `static` → `/static`, `media` → `/app/media` | Миграции, сборка статики, Gunicorn |
| `frontend` | `kittygram_frontend` / `<login>/kittygram_frontend` | `static` → `/static` | Копирует собранный фронтенд в `static` |
| `gateway` | `kittygram_gateway` / `<login>/kittygram_gateway` | `static` → `/static`, `media` → `/media` | Раздача статики/медиа и проксирование API/админки; порт `9000:80` |

Как устроен volume `static`:

- `frontend` копирует `/app/build/.` в `/static/`: появляются `/static/index.html`,
  `/static/favicon.ico` и `/static/static/{js,css,media}/...`;
- `backend` выполняет `collectstatic` в `/app/collected_static` и копирует результат
  в `/static/static/`: появляются `/static/static/admin/...` и
  `/static/static/rest_framework/...`.

Благодаря этому правило `location / { alias /static/; }` одинаково корректно
отдаёт и `/static/js/main.<hash>.js`, и `/static/admin/css/base.css`, не затирая
файлы одного сервиса файлами другого.

## Локальный запуск в Docker

1. Создайте `.env` из шаблона:

   ```bash
   cp .env.example .env
   ```

2. Соберите и запустите контейнеры:

   ```bash
   docker compose up -d --build
   docker compose ps
   ```

   Если на машине установлен `docker-compose` v1, используйте `docker-compose`
   вместо `docker compose`.

3. Создайте суперпользователя для админки:

   ```bash
   docker compose exec backend python manage.py createsuperuser
   ```

4. Откройте проект:
   - Kittygram: <http://localhost:9000/>
   - Админка: <http://localhost:9000/admin/>
   - API: <http://localhost:9000/api/>

Остановить контейнеры (данные в volumes сохранятся):

```bash
docker compose down
```

Флаг `docker compose down -v` удалит volumes, включая базу данных и медиафайлы.

## Код-стайл (PEP 8) и тесты

Код `backend/` соответствует PEP 8 (длина строки до 79 символов, сортировка
импортов, без заглушек `# noqa`). Настройки лежат в `pyproject.toml` (ruff) и
`setup.cfg` (flake8).

```bash
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt ruff flake8

ruff check backend/
ruff format --check backend/
flake8 backend/

# Быстрый запуск Django-тестов без поднятого PostgreSQL:
cd backend
USE_SQLITE=True python manage.py test
```

Тесты фронтенда:

```bash
cd frontend
npm ci
CI=true npm test -- --watchAll=false
```

## CI/CD: GitHub Actions

Workflow находится в `.github/workflows/main.yml` и запускается при пуше в `main`:

1. `backend_tests` — поднимает сервис `postgres:13`, устанавливает зависимости,
   запускает `ruff check backend/` и `python manage.py test`.
2. `frontend_tests` — выполняет `npm ci` и тесты React (`CI=true`).
3. `build_backend_and_push`, `build_frontend_and_push`, `build_gateway_and_push` —
   запускаются параллельно **только после успеха обоих тестовых джобов** и
   публикуют `<DOCKER_USERNAME>/kittygram_{backend,frontend,gateway}:latest`.
4. `send_telegram` — отправляет сообщение в Telegram при успехе всех предыдущих
   джобов.

### Секреты репозитория

Добавьте их в **GitHub → Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Что указать |
| --- | --- |
| `DOCKER_USERNAME` | Логин на Docker Hub |
| `DOCKER_PASSWORD` | Docker Hub **Access Token** с правами Read & Write (не пароль аккаунта) |
| `TELEGRAM_TOKEN` | Токен бота от `@BotFather` |
| `TELEGRAM_TO` | Ваш `chat_id` (можно узнать через `@userinfobot`) |

Перед проверкой Telegram-уведомлений откройте своего бота и нажмите **Start**
(`/start`), иначе Telegram не разрешит боту написать вам первым.

Репозитории `kittygram_backend`, `kittygram_frontend` и `kittygram_gateway` на
Docker Hub должны быть **публичными**: автотест Практикума проверяет их через
публичный API Docker Hub.

Файл `kittygram_workflow.yml` в корне — точная копия `.github/workflows/main.yml`.
Если меняете workflow, обновите и копию:

```bash
cp .github/workflows/main.yml kittygram_workflow.yml
```

## Деплой на сервер рядом с Taski

1. На сервере создайте директорию `~/kittygram` и скопируйте в неё
   `docker-compose.production.yml` и подготовленный `.env`:

   ```bash
   mkdir -p ~/kittygram
   scp docker-compose.production.yml <user>@<server-ip>:~/kittygram/
   scp .env <user>@<server-ip>:~/kittygram/
   ```

2. Проверьте боевой `.env` на сервере:

   ```dotenv
   POSTGRES_DB=kittygram
   POSTGRES_USER=kittygram_user
   POSTGRES_PASSWORD=<сильный_пароль_БД>
   DB_NAME=kittygram
   DB_HOST=db
   DB_PORT=5432

   SECRET_KEY=<длинный_случайный_ключ>
   DEBUG=False
   ALLOWED_HOSTS=localhost,127.0.0.1,backend,<server-ip>,kittygram.<домен>
   CSRF_TRUSTED_ORIGINS=https://kittygram.<домен>
   USE_SQLITE=False

   DOCKER_USERNAME=<ваш_логин_на_Docker_Hub>
   ```

   Сгенерировать `SECRET_KEY` можно командой
   `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
   Если используете ключ со спецсимволами (`#`, `$`, пробелы), заключите значение
   в двойные кавычки в `.env`.

3. Запустите проект из готовых образов и создайте суперпользователя:

   ```bash
   cd ~/kittygram
   docker compose -f docker-compose.production.yml pull
   docker compose -f docker-compose.production.yml up -d
   docker compose -f docker-compose.production.yml exec backend \
       python manage.py createsuperuser
   ```

   Gateway Kittygram слушает `9000:80`, поэтому не конфликтует с портом gateway
   Taski (например, `8000:80`).

4. Настройте серверный Nginx, который уже раздаёт Taski, чтобы он проксировал
   домен Kittygram на `127.0.0.1:9000`. Пример
   `/etc/nginx/sites-available/kittygram`:

   ```nginx
   server {
       listen 80;
       server_name kittygram.<домен>;
       client_max_body_size 20M;

       location / {
           proxy_pass http://127.0.0.1:9000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```

   Активируйте конфигурацию, проверьте её и включите HTTPS для обоих проектов:

   ```bash
   sudo ln -s /etc/nginx/sites-available/kittygram /etc/nginx/sites-enabled/
   sudo nginx -t
   sudo systemctl reload nginx
   sudo certbot --nginx -d kittygram.<домен> -d taski.<домен>
   ```

   Оба домена должны смотреть на IP этого сервера: автотест проверяет, что
   Kittygram и Taski доступны по HTTPS на одном IP.

5. Обновление после успешного пуша в `main` (образы уже опубликованы Actions):

   ```bash
   cd ~/kittygram
   docker compose -f docker-compose.production.yml pull
   docker compose -f docker-compose.production.yml up -d
   docker image prune -f
   ```

## Файл `tests.yml` и автотесты Практикума

Перед запуском полного набора автотестов замените значения-заглушки в `tests.yml`
на реальные данные (`kittygram_domain`, `taski_domain` — с `https://`,
`dockerhub_username` — ваш логин на Docker Hub), затем выполните из корня
репозитория:

```bash
pytest
```

---

## Как работать с репозиторием финального задания

### Что нужно сделать

Настроить запуск проекта Kittygram в контейнерах и CI/CD с помощью GitHub Actions

### Как проверить работу с помощью автотестов

В корне репозитория создайте файл tests.yml со следующим содержимым:

```yaml
repo_owner: ваш_логин_на_гитхабе
kittygram_domain: полная ссылка (https://доменное_имя) на ваш проект Kittygram
taski_domain: полная ссылка (https://доменное_имя) на ваш проект Taski
dockerhub_username: ваш_логин_на_докерхабе
```

Скопируйте содержимое файла `.github/workflows/main.yml` в файл `kittygram_workflow.yml` в корневой директории проекта.

Для локального запуска тестов создайте виртуальное окружение, установите в него зависимости из backend/requirements.txt и запустите в корневой директории проекта `pytest`.

### Чек-лист для проверки перед отправкой задания

- Проект Taski доступен по доменному имени, указанному в `tests.yml`.
- Проект Kittygram доступен по доменному имени, указанному в `tests.yml`.
- Пуш в ветку main запускает тестирование и деплой Kittygram, а после успешного деплоя вам приходит сообщение в телеграм.
- В корне проекта есть файл `kittygram_workflow.yml`.
