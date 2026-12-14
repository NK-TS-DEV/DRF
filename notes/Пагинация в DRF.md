---
title: Пагинация в DRF
date: 2026-12-13
tags:
  - django
  - drf
  - postgres
  - performance
  - drf-library
aliases:
  - Pagination
  - Пагинация
project: DRF / library
---

# Пагинация в DRF

**Пагинация** — отдавать большой список **частями (страницами)**, а не целиком.

> [!abstract] Кратко
> - Без пагинации `GET /api/books/` тянет **все** строки из БД, сериализует их и шлёт огромный JSON.
> - Внутри пагинация = SQL `LIMIT` / `OFFSET` (или `WHERE id > X` у курсора).
> - В DRF три встроенных класса: `PageNumberPagination`, `LimitOffsetPagination`, `CursorPagination`.
> - Включается глобально в `REST_FRAMEWORK` или на конкретном view через `pagination_class`.

## Зачем

В таблице `Book` 100 000 записей. Без пагинации запрос:

1. достаёт **все** 100 000 строк из Postgres;
2. сериализует их в Python — медленно, много памяти;
3. отправляет клиенту JSON на мегабайты, хотя показать нужно 20.

С пагинацией: `GET /api/books/?page=1` → 20 книг + ссылка на следующую страницу.

## Как работает внутри

Всё сводится к SQL:

```sql
-- страница 3, по 20 на странице
SELECT * FROM book ORDER BY id LIMIT 20 OFFSET 40;
SELECT COUNT(*) FROM book;   -- чтобы знать, сколько всего страниц
```

В Django это срез QuerySet:

```python
Book.objects.order_by("id")[40:60]   # → LIMIT 20 OFFSET 40 в SQL
```

> [!info] QuerySet ленивый
> Срез QuerySet **не загружает** все строки в Python — он превращается в `LIMIT/OFFSET` прямо в SQL.
> А вот `list(Book.objects.all())[40:60]` сначала загрузит **всё**, и только потом отрежет кусок в памяти.

DRF делает это сам в `ListAPIView` / `ModelViewSet`: берёт `queryset` → режет пагинатором → сериализует только кусок → оборачивает ответ:

```json
{
  "count": 100000,
  "next": "http://localhost:8000/api/books/?page=4",
  "previous": "http://localhost:8000/api/books/?page=2",
  "results": [
    { "id": 41, "title": "..." }
  ]
}
```

```mermaid
graph LR
    A[GET /api/books/?page=3] --> B[ViewSet.list]
    B --> C[paginate_queryset]
    C --> D["SQL: LIMIT 20 OFFSET 40<br/>+ COUNT(*)"]
    D --> E[Serializer — только 20 объектов]
    E --> F["get_paginated_response<br/>count / next / previous / results"]
```

## Три встроенных вида

| Класс | Запрос | Как устроен | Подходит для |
|---|---|---|---|
| `PageNumberPagination` | `?page=3` | `OFFSET (page-1)*size` | классические страницы 1, 2, 3… |
| `LimitOffsetPagination` | `?limit=20&offset=40` | `LIMIT/OFFSET` напрямую | клиент сам решает, сколько и откуда |
| `CursorPagination` | `?cursor=cD0yMDI2...` | `WHERE id > последний LIMIT 20` | бесконечные ленты, большие таблицы |

## Компромиссы

### Page / LimitOffset

- ➕ Просто, можно прыгнуть на страницу 500, есть общее число `count`.
- ➖ **Производительность:** `OFFSET 100000` — Postgres читает и **выбрасывает** 100 000 строк. Чем дальше страница, тем медленнее.
- ➖ На каждый запрос — лишний `COUNT(*)`, на больших таблицах это дорого.
- ➖ **Консистентность:** если между страницами 1 и 2 добавили книгу — записи сдвинутся, одна покажется дважды или пропадёт.

### Cursor

- ➕ Быстро на любой глубине: `WHERE id > X` идёт по индексу, ничего не пропускает вхолостую.
- ➕ Нет сдвигов при вставках — стабильная лента.
- ➖ Нельзя перейти на «страницу 500» — только вперёд / назад.
- ➖ Нет `count`.
- ➖ Нужна стабильная сортировка по уникальному полю с индексом. По умолчанию `ordering = "-created"` — если такого поля нет, задать своё.

## Как включить

### Глобально — `settings.py`

```python
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}
```

### Свой класс с настройками — например, `library/pagination.py`

```python
from rest_framework.pagination import PageNumberPagination, CursorPagination


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"   # клиент может попросить ?page_size=50
    max_page_size = 100                   # но не больше 100


class ReviewCursorPagination(CursorPagination):
    page_size = 20
    ordering = "-id"                      # уникальное поле с индексом
```

### Точечно — на конкретном view

```python
class ReviewViewSet(viewsets.ModelViewSet):
    queryset = Review.objects.order_by("-id")
    serializer_class = ReviewSerializer
    pagination_class = ReviewCursorPagination
```

> [!danger] Всегда ставь `max_page_size`
> Если клиент может задать `?page_size=`, без потолка запрос `?page_size=10000000` вернёт ту же проблему «отдать всё» — и сделать это может кто угодно (DoS своими руками).

> [!warning] Всегда сортируй queryset
> Без `order_by` Postgres не гарантирует порядок строк → записи «прыгают» между страницами.
> DRF предупредит: `UnorderedObjectListWarning: Pagination may yield inconsistent results`.

## Статус в проекте

- [ ] Пагинация **не настроена**: в `settings.py` нет блока `REST_FRAMEWORK`, пагинаторов в коде нет → списки `Book`, `Review`, `authors` отдаются целиком.
- [ ] Добавить `REST_FRAMEWORK` с `DEFAULT_PAGINATION_CLASS` и `PAGE_SIZE`
- [ ] Проверить, что у всех `queryset` есть `order_by`
- [ ] Для отзывов рассмотреть `CursorPagination`

## Вопросы для самопроверки

> [!question]- Почему `Book.objects.all()[40:60]` не грузит все книги, а `list(Book.objects.all())[40:60]` грузит?
> QuerySet ленивый: срез на нём добавляет `LIMIT 20 OFFSET 40` в SQL, и запрос выполняется только когда данные реально нужны. `list(...)` сначала **выполняет** запрос целиком и загружает все объекты в память, а срез потом делается уже по Python-списку.

> [!question]- Зачем пагинации обязательна сортировка?
> Без `ORDER BY` база может возвращать строки в любом порядке (и он может меняться между запросами — после `UPDATE`, `VACUUM`, параллельного сканирования). Тогда одна запись окажется на двух страницах, а другая — ни на одной. Отсюда `UnorderedObjectListWarning`.

> [!question]- В ленте отзывов новые записи появляются каждую секунду. Какой пагинатор?
> `CursorPagination`: курсор запоминает «после какой записи продолжать», поэтому новые вставки не сдвигают страницы — нет дублей и пропусков. Плюс `WHERE id < X` по индексу быстрый на любой глубине.

> [!question]- Почему `?page=5000` медленнее, чем `?page=1`?
> `OFFSET 99980` заставляет Postgres прочитать и отбросить ~100 000 строк перед тем, как вернуть 20. Курсор (`WHERE id > X`) сразу прыгает в нужное место по индексу.
