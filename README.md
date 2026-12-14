# DRF Book Catalog

## Запуск
```bash
docker compose up -d
cd library
python manage.py migrate
python manage.py seed_books --mode optimized
python manage.py runserver
```

## Оптимизация: до / после
| Что | Наивно | Оптимизировано |
|---|---|---|
| seed_books (2000 книг, 10000 отзывов) | 12 100 запросов, 26.5 с | 13 запросов, 0.58 с |
| GET список 20 книг | 61 запрос | 2 запроса |

- seed: `create()` в цикле → `bulk_create(batch_size=1000)` + `transaction.atomic()`
- список: N+1 → `select_related("author")` + `annotate(Count, Avg)`
- тест: `python manage.py test Book` (проверяет ≤ 3 запросов)

## Примеры запросов
```bash
# список (страница 1, по 20)
curl "http://127.0.0.1:8000/api/v1/booklist"
# фильтр по автору, рейтингу и году
curl "http://127.0.0.1:8000/api/v1/booklist?author=1&min_rating=4&year=2020"
# поиск по названию + сортировка по рейтингу
curl "http://127.0.0.1:8000/api/v1/booklist?search=Книга&ordering=-avg_rating"
# вторая страница
curl "http://127.0.0.1:8000/api/v1/booklist?page=2"
# одна книга
curl "http://127.0.0.1:8000/api/v1/book/1/"
```
