---
title: Docker + Django — разбор проблем запуска
date: 2026-12-13
tags:
  - django
  - docker
  - postgres
  - debugging
  - drf-library
aliases:
  - Проблемы запуска DRF library
project: DRF / library
---

# Docker + Django — разбор проблем запуска

Проект: `~/Pythonprojects/DRF` (Django + DRF, Postgres, Redis в `docker-compose`).
Чинили по цепочке: каждое исправление открывало следующую проблему.

> [!abstract] Кратко
> 1. Контейнер `web` не находил `manage.py` → `working_dir: /app/library`
> 2. Django в контейнере ходил в БД на `localhost` → `DB_HOST: db` в `environment`
> 3. IDE получала `28P01` → порт 5432 занят Postgres из Windows → Docker перевешен на `5434`
> 4. `ALLOWED_HOSTS = []` игнорировал `.env` → читаем список из переменной окружения
> 5. Локальный `runserver` падал с `DEBUG is False` → `.env` искался не в той папке

## Структура проекта

```
DRF/                      ← монтируется в контейнер как /app
├── .env                  ← один .env на докер и локальный запуск
├── docker-compose.yml
├── Dockerfile
└── library/              ← здесь manage.py  (/app/library)
    ├── manage.py
    └── library/
        └── settings.py   ← BASE_DIR = DRF/library
```

---

## 1. `can't open file '/app/manage.py'`

**Симптом**

```
web-1 | python: can't open file '/app/manage.py': [Errno 2] No such file or directory
drf-web-1   Exited (2)
```

**Причина:** `WORKDIR /app`, а `manage.py` лежит в `/app/library/`.

> [!tip] Как диагностировать
> `docker compose ps -a` — какой контейнер упал (`Exited`),
> `docker compose logs --tail=50 web` — почему.
> Упал `web`, а не `db`: строки `database system was not properly shut down; automatic recovery` у Postgres — это нормальное восстановление после жёсткого выключения WSL, не ошибка.

**Решение** — `docker-compose.yml`:

```yaml
web:
  build: .
  working_dir: /app/library
  command: python manage.py runserver 0.0.0.0:8000
```

**Почему `working_dir`, а не `cd` в `command`:** рабочая папка применяется ко всем процессам контейнера, поэтому `docker compose exec web python manage.py migrate` тоже работает без `cd`.

Альтернатива — перенести `manage.py` в корень (стандартная раскладка), но это требует правки `BASE_DIR` и путей.

---

## 2. `connection to server at "127.0.0.1", port 5432 failed: Connection refused`

**Причина:** в `.env` стоит `DB_HOST=localhost`. Внутри контейнера `localhost` — это **сам контейнер `web`**, а Postgres живёт в соседнем контейнере `db`.

> [!info] Сеть docker-compose
> Compose создаёт общую сеть со встроенным DNS: **имя сервиса = hostname**.
> Из `web` база доступна как `db:5432`, Redis — как `redis:6379`. IP контейнеров меняются, имена — нет.

**Решение** — переопределить только для контейнера, `.env` не трогать:

```yaml
web:
  env_file:
    - .env
  environment:          # перекрывает значения из env_file
    DB_HOST: db
    DB_PORT: "5432"
    REDIS_URL: redis://redis:6379/0
```

Итог: `.env` остаётся с `localhost` для локального запуска, а контейнер получает свои значения.

После этого — применить миграции в новой БД:

```bash
docker compose exec web python manage.py migrate
```

---

## 3. IDE: `[28P01] password authentication failed for user "library_user"`

**Симптом:** в DataGrip/PyCharm ошибка с «кракозябрами»:

```
[28P01] ��������: ���������� "library_user" �� ������� ...
```

> [!warning] Ключевая подсказка — язык ошибки
> Postgres на `alpine` не имеет локалей и отвечает **только по-английски**.
> Русское сообщение в cp1251 → отвечает **Postgres, установленный в Windows**, а не докерный.

**Проверки, которые это доказали**

```bash
# 1. В логах докерной БД нет FATAL — значит запрос туда не доходил
docker compose logs db | grep -i fatal

# 2. Внутри контейнера логин работает
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "select current_user;"'
```

```powershell
# 3. Кто слушает 5432 в Windows
Get-Service *postgres*
Get-NetTCPConnection -LocalPort 5432 -State Listen
```

```
postgresql-x64-17   Running
postgresql-x64-18   Running   (занял 5433)

0.0.0.0  (IPv4) → postgres            ← Windows
::       (IPv6) → com.docker.backend  ← Docker
```

**Причина:** порт 5432 заняли два сервера. `localhost` → `127.0.0.1` (IPv4) → попадаем в Windows-Postgres, где нет `library_user`.

**Решение** — перевесить Docker на свободный порт хоста:

```yaml
db:
  ports:
    - "5434:5432"     # ХОСТ:КОНТЕЙНЕР
```

```dotenv
# .env — для IDE и локального Django
DB_PORT=5434
```

В IDE: **Host** `localhost`, **Port** `5434`.

> [!note] Почему в контейнере `DB_PORT: "5432"`
> Проброс меняет только «дверь» снаружи. Внутри docker-сети Postgres по-прежнему на 5432, а `env_file` подтянул бы 5434 → нужно переопределение в `environment`.

---

## 4. `ALLOWED_HOSTS = []`

**Что это:** список доменов, на которые Django отвечает (проверка заголовка `Host`). Чужой хост → `400 Bad Request`. Защищает от подмены `Host` (например, в ссылках сброса пароля).

> [!info] Подвох с пустым списком
> При `DEBUG=True` пустой `[]` = `['localhost', '127.0.0.1', '[::1]']`. При `DEBUG=False` — отклоняется всё, а `runserver` вообще не запускается.

**Проблема:** в `.env` был `ALLOWED_HOSTS=localhost`, но `settings.py` его не читал.

**Решение** — `settings.py`:

```python
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]
```

```dotenv
ALLOWED_HOSTS=localhost,127.0.0.1
```

- `""` по умолчанию, а не `"*"` — забыли переменную → закрыто, а не открыто для всех.
- `strip()` — `"localhost, 127.0.0.1"` не даст хост с пробелом.
- `if h.strip()` — пустая строка или хвостовая запятая не создадут пустой хост.

Проверка:

```bash
curl -s -o /dev/null -w "%{http_code}\n" -H "Host: evil.com" http://localhost:8000/   # 400
```

> [!danger] Никогда
> `ALLOWED_HOSTS = ["*"]` в продакшене — защита полностью отключена.

---

## 5. Локально: `CommandError: You must set settings.ALLOWED_HOSTS if DEBUG is False`

**Причина:** `.env` искался не там.

```python
BASE_DIR = Path(__file__).resolve().parent.parent   # DRF/library
load_dotenv(BASE_DIR / '.env')                       # DRF/library/.env ❌ нет файла
```

`load_dotenv` **молча** ничего не загрузил → сработали дефолты `os.getenv`:
`DEBUG=False`, `ALLOWED_HOSTS=[]`, `DB_PORT=5432` (следом была бы ошибка из п.3).

В Docker это было незаметно — там переменные передаёт `env_file`.

**Решение** — `settings.py`:

```python
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / '.env')   # DRF/.env ✅
```

Заодно удалён дублирующийся `BASE_DIR`.

> [!tip] Почему в контейнере ничего не сломалось
> `load_dotenv` по умолчанию `override=False` — не перезаписывает уже заданные переменные. Поэтому `DB_HOST: db` из `environment` compose остаётся главным. На этом держится схема «один `.env` на два способа запуска».

Альтернатива: `load_dotenv()` без аргументов (сам ищет `.env` вверх по папкам) — гибче, но неявно: может подхватить чужой `.env` из промежуточной папки.

---

## Шпаргалка: два способа запуска

| | Docker | Локально (`.venv`) |
|---|---|---|
| Откуда | `docker compose up` | `cd library && python manage.py runserver` |
| Переменные | `env_file` + `environment` | `load_dotenv(BASE_DIR.parent / '.env')` |
| БД | `db:5432` | `localhost:5434` |
| Redis | `redis:6379` | `localhost:6379` |

> [!warning] Порт 8000
> Если контейнер `web` запущен, он держит 8000 — локально запускай `runserver 8001` или `docker compose stop web`.
> Порт в `command` (`runserver 0.0.0.0:XXXX`) и правая часть `ports: "YYYY:XXXX"` **должны совпадать**.

## Итоговые правки

**`docker-compose.yml`**

```yaml
services:
  db:
    image: postgres:15-alpine
    volumes:
      - postgres_data:/var/lib/postgresql/data
    environment:
      POSTGRES_DB: ${DB_NAME}
      POSTGRES_USER: ${DB_USER}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    ports:
      - "5434:5432"

  web:
    build: .
    working_dir: /app/library
    command: python manage.py runserver 0.0.0.0:8000
    ports:
      - "8000:8000"
    env_file:
      - .env
    environment:
      DB_HOST: db
      DB_PORT: "5432"
      REDIS_URL: redis://redis:6379/0
```

**`.env`** (без секретов)

```dotenv
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DB_HOST=localhost
DB_PORT=5434
REDIS_URL=redis://localhost:6379/0
```

**`library/library/settings.py`**

```python
load_dotenv(BASE_DIR.parent / '.env')
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]
```

## TODO

- [ ] `healthcheck` для `db` + `depends_on: condition: service_healthy`
- [ ] Убрать устаревшую строку `version: '3.8'` из compose
- [ ] Не запускаться без `SECRET_KEY` (убрать `"fallback-secret-key"`)
- [ ] `makemigrations` для приложений `Book`, `Review`, `authors`
- [ ] Для прода: `ports: "127.0.0.1:5434:5432"`, чтобы БД не торчала наружу

## Вопросы для самопроверки

> [!question]- Почему `localhost` в контейнере `web` не указывает на Postgres, хотя у `db` есть `ports: "5434:5432"`?
> У каждого контейнера свой сетевой namespace: `localhost` — это сам контейнер. Проброс `ports` нужен для доступа **с хоста** (IDE, локальный Django), а контейнеры общаются по имени сервиса в docker-сети.

> [!question]- Что победит: `DB_HOST` из `env_file` или из `environment`?
> `environment` — он перекрывает `env_file`.

> [!question]- Что сломается с `load_dotenv(..., override=True)`?
> В контейнере `.env` (`/app/.env`) перезапишет `DB_HOST=db` на `localhost` и `DB_PORT` на `5434` → Django в контейнере снова не найдёт БД.

> [!question]- Сохранятся ли данные после `docker compose down`? А после `down -v`?
> После `down` — да, данные в именованном volume `postgres_data`. `down -v` удаляет volume → база пустая, миграции заново.
