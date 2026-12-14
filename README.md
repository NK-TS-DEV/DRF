# DRF Book Catalog

API каталога книг: список с пагинацией, фильтрами, поиском и сортировкой, без N+1 запросов.

Стек: Django 6.1, DRF, django-filter, PostgreSQL 15, Redis, Docker Compose.

## Быстрый старт (Docker)

```bash
cp .env.example .env                 # значения по умолчанию работают сразу
docker compose up -d --build

docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_books --mode optimized   # 2000 книг, 10000 отзывов
docker compose exec web python manage.py test Book Review
```

API: <http://localhost:8000/api/books/>

| Сервис | Порт на хосте | Примечание |
|---|---|---|
| web (Django) | `8000` | |
| db (PostgreSQL) | `5434` | не 5432, чтобы не конфликтовать с локально установленным Postgres |
| redis | `6379` | |

## Локальный запуск (без контейнера web)

```bash
cp .env.example .env
docker compose up -d db redis        # только БД и Redis
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cd library                           # здесь manage.py
python manage.py migrate
python manage.py seed_books --mode optimized
python manage.py test Book Review
python manage.py runserver           # порт 8000 должен быть свободен (docker compose stop web)
```

`.env` лежит в корне репозитория. На хосте Django ходит в `localhost:5434`, в контейнере web — в `db:5432`
(переопределено в `environment` в `docker-compose.yml`).

## Эндпоинты

| Метод | Путь | Описание |
|---|---|---|
| GET | `/api/books/` | список книг, по 20 на страницу |
| GET, PUT, PATCH, DELETE | `/api/books/<id>/` | одна книга |

Параметры списка:

| Параметр | Пример | Что делает |
|---|---|---|
| `page` | `?page=2` | номер страницы |
| `author` | `?author=1` | книги автора по id |
| `min_rating`, `max_rating` | `?min_rating=4` | фильтр по среднему рейтингу |
| `year` | `?year=2020` | год публикации |
| `search` | `?search=Книга` | поиск по названию |
| `ordering` | `?ordering=-avg_rating` | сортировка: `title`, `publish_date`, `reviews_count`, `avg_rating` (`-` — по убыванию) |

Особенности фильтров и сортировки:

- `min_rating` / `max_rating` фильтруют по агрегату `AVG`, поэтому в SQL это `HAVING`, а не `WHERE`.
  Книги **без отзывов** (`avg_rating = null`) в такие выборки не попадают.
- Книги без отзывов при сортировке по `avg_rating` **всегда в конце** — и при `-avg_rating`, и при `avg_rating`.
  В Postgres `NULL` по умолчанию идёт первым при `DESC`, поэтому используется `NullsLastOrderingFilter`
  (`Book/filter.py`): `F(field).desc(nulls_last=True)`.
- К любой сортировке добавляется `id` как тай-брейкер: у многих книг одинаковый рейтинг, и без уникального
  ключа одна книга могла бы попасть на две страницы.

## Примеры запросов

```bash
# список (страница 1, по 20)
curl "http://localhost:8000/api/books/"

# вторая страница
curl "http://localhost:8000/api/books/?page=2"

# фильтр по автору, рейтингу и году
curl "http://localhost:8000/api/books/?author=1&min_rating=4&year=2020"

# поиск по названию + сортировка по рейтингу (кириллицу кодирует --data-urlencode)
curl -G "http://localhost:8000/api/books/" --data-urlencode "search=Книга" --data-urlencode "ordering=-avg_rating"

# одна книга: id берём из списка — после повторного seed_books id не начинаются с 1
ID=$(curl -s "http://localhost:8000/api/books/" | python3 -c "import sys, json; print(json.load(sys.stdin)['results'][0]['id'])")
curl "http://localhost:8000/api/books/$ID/"
```

Ответ списка:

```json
{
  "count": 2000,
  "next": "http://localhost:8000/api/books/?page=2",
  "previous": null,
  "results": [
    {
      "id": 10008,
      "title": "Книга 0",
      "publish_date": null,
      "author": {"id": 568, "name": "Автор 59", "bio": ""},
      "reviews_count": 5,
      "avg_rating": 2.6
    }
  ]
}
```

## Оптимизация: до / после

Данные: 100 авторов, 2000 книг, 10 000 отзывов (`seed_books`).

| Что | До | После |
|---|---|---|
| `seed_books` — наполнение БД | 12 100 запросов, 26.5 с | 13 запросов, 0.58 с |
| `GET /api/books/` — страница из 20 книг | **62 запроса**, ~55 мс | **2 запроса**, ~9 мс |

Время — медиана 10 запросов на локальной машине (WSL2 + Postgres в Docker), ориентир, а не бенчмарк.

### Что изменено

**Наполнение БД** — `seed_books --mode naive` vs `--mode optimized`:
- `create()` в цикле (один `INSERT` на объект) → `bulk_create(batch_size=1000)`;
- всё в `transaction.atomic()` — один коммит вместо тысяч.

**Список книг** — N+1 → 2 запроса:

```python
# до: NaiveBookApiView — на каждую книгу +3 запроса
#   book.author                         → SELECT автора
#   book.reviews.count()                → SELECT COUNT(*)
#   book.reviews.aggregate(Avg(...))    → SELECT AVG(...)
# итого: COUNT для пагинации + SELECT книг + 3 × 20 = 62

# после: BookApiView
Book.objects.select_related("author").annotate(
    reviews_count=Count("reviews"),
    avg_rating=Avg("reviews__rating"),
)
# 1) SELECT COUNT(*) — для пагинации
# 2) SELECT книги + JOIN автора + COUNT/AVG через GROUP BY — один запрос
```

### Как это проверяется

`Book/tests.py` фиксирует **точное** число запросов через `assertNumQueries` — тест упадёт и при регрессе
(кто-то убрал `select_related`), и при неожиданном изменении в обратную сторону.

Тестовые данные — 30 книг в 4 группах: avg 4.67, avg 4.00 (граница для `min_rating=4`), avg 2.00 и без отзывов (`null`).

| Тест | Что проверяет |
|---|---|
| `test_optimized_list_queries` | `GET /api/books/` — ровно **2** запроса |
| `test_naive_list_queries` | `NaiveBookApiView` (тот же ответ, без оптимизаций) — ровно **62** запроса |
| `test_min_rating_filters_by_aggregate` | `?min_rating=4` — 20 книг (граница 4.00 включена), все `avg ≥ 4`, по-прежнему **2** запроса |
| `test_max_rating_excludes_books_without_reviews` | `?max_rating=3` — только avg 2.00, книги с `null` не попадают |
| `test_ordering_by_avg_rating_desc_nulls_last` | `?ordering=-avg_rating` — по убыванию, `null` в конце, **2** запроса |
| `test_ordering_by_avg_rating_asc_nulls_last` | `?ordering=avg_rating` — по возрастанию, `null` в конце |
| `test_ordering_is_stable_across_pages` | все 30 книг на страницах ровно по одному разу |

`Review/tests.py` — CHECK-constraint рейтинга (см. ниже).

`NaiveBookApiView` намеренно не подключён в `urls.py`: медленный эндпоинт не должен быть доступен снаружи,
тест вызывает его напрямую через `APIRequestFactory`.

```bash
python manage.py test Book Review -v 2
```

## Целостность данных: рейтинг 1–5

Валидаторы `MinValueValidator`/`MaxValueValidator` срабатывают только в сериализаторах и `full_clean()`.
`bulk_create()` (его использует `seed_books`), `.update()` и сырой SQL их **обходят**. Поэтому ограничение
продублировано в самой БД (`Review/migrations/0002_review_rating_check.py`):

```python
class Meta:
    constraints = [
        models.CheckConstraint(
            condition=models.Q(rating__gte=1, rating__lte=5),   # в Django 6 — condition=, не check=
            name="review_rating_between_1_and_5",
        ),
    ]
```

```sql
ALTER TABLE "Review_review" ADD CONSTRAINT "review_rating_between_1_and_5"
    CHECK (("rating" >= 1 AND "rating" <= 5));
```

Тесты `Review/tests.py` проверяют, что `bulk_create(rating=0|6)` и `.update(rating=10)` падают с `IntegrityError`,
а границы 1 и 5 проходят.

## Нагрузочное тестирование (Locust)

```bash
cd library
locust -f locustfile.py --host http://localhost:8000
# UI: http://localhost:8089
```

> `one_book` запрашивает случайные id в диапазоне из `locustfile.py`. После повторного `seed_books`
> id меняются — поправь диапазон под текущие данные.
