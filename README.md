# DRF Book Catalog

A book catalog API with pagination, filtering, search, sorting, and query-optimized data access.

**Stack:** Django 6.1, Django REST Framework, django-filter, PostgreSQL 15, Redis, and Docker Compose.

## Quick Start with Docker

```bash
cp .env.example .env
docker compose up -d --build

docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_books --mode optimized   # 2,000 books, 10,000 reviews
docker compose exec web python manage.py test Book Review
```

API: <http://localhost:8000/api/books/>

| Service | Host port | Notes |
|---|---:|---|
| `web` (Django) | `8000` | |
| `db` (PostgreSQL) | `5434` | Avoids a conflict with a local PostgreSQL installation |
| `redis` | `6379` | |

## Local Setup Without the Web Container

```bash
cp .env.example .env
docker compose up -d db redis

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd library
python manage.py migrate
python manage.py seed_books --mode optimized
python manage.py test Book Review
python manage.py runserver
```

The `.env` file belongs in the repository root. Django uses `localhost:5434` on the host and `db:5432` inside the web container. The container hostname and port are overridden through `environment` in `docker-compose.yml`.

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/books/` | Paginated book list |
| `GET`, `PUT`, `PATCH`, `DELETE` | `/api/books/<id>/` | Retrieve or modify a book |

### List Parameters

| Parameter | Example | Description |
|---|---|---|
| `page` | `?page=2` | Page number |
| `author` | `?author=1` | Filter by author ID |
| `min_rating`, `max_rating` | `?min_rating=4` | Filter by average rating |
| `year` | `?year=2020` | Filter by publication year |
| `search` | `?search=Book` | Search by title |
| `ordering` | `?ordering=-avg_rating` | Sort by `title`, `publish_date`, `reviews_count`, or `avg_rating`; prefix with `-` for descending order |

### Filtering and Sorting Notes

- `min_rating` and `max_rating` filter an `AVG` aggregate, so the query uses `HAVING` rather than `WHERE`.
- Books without reviews have `avg_rating = null` and do not match rating filters.
- Books without reviews are always sorted last, both for `ordering=-avg_rating` and `ordering=avg_rating`.
- PostgreSQL places `NULL` before other values in descending order by default, so `NullsLastOrderingFilter` in `Book/filter.py` applies `F(field).desc(nulls_last=True)`.
- Every sort includes `id` as a tie-breaker. Because many books can have the same rating, a stable unique key prevents books from shifting between pages.

## Request Examples

```bash
# First page, 20 books per page
curl "http://localhost:8000/api/books/"

# Second page
curl "http://localhost:8000/api/books/?page=2"

# Filter by author, rating, and year
curl "http://localhost:8000/api/books/?author=1&min_rating=4&year=2020"

# Search and sort by average rating
curl -G "http://localhost:8000/api/books/" \
  --data-urlencode "search=Book" \
  --data-urlencode "ordering=-avg_rating"

# Retrieve one book
ID=$(curl -s "http://localhost:8000/api/books/" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['results'][0]['id'])")
curl "http://localhost:8000/api/books/$ID/"
```

Example list response:

```json
{
  "count": 2000,
  "next": "http://localhost:8000/api/books/?page=2",
  "previous": null,
  "results": [
    {
      "id": 10008,
      "title": "Book 0",
      "publish_date": null,
      "author": {"id": 568, "name": "Author 59", "bio": ""},
      "reviews_count": 5,
      "avg_rating": 2.6
    }
  ]
}
```

## Performance: Before and After

Test data: 100 authors, 2,000 books, and 10,000 reviews created by `seed_books`.

| Operation | Before | After |
|---|---:|---:|
| `seed_books` | 12,100 queries, 26.5 s | 13 queries, 0.58 s |
| `GET /api/books/` (20 books) | **62 queries**, about 55 ms | **2 queries**, about 9 ms |

Timing values are the median of 10 runs on a local WSL2 environment with PostgreSQL in Docker. They are indicative, not a benchmark.

### What Changed

**Database seeding:** `seed_books --mode naive` versus `--mode optimized`

- Repeated `create()` calls (one `INSERT` per object) were replaced with `bulk_create(batch_size=1000)`.
- All seeding work is wrapped in `transaction.atomic()`, replacing thousands of commits with one commit.

**Book list:** N+1 queries reduced to 2 queries

```python
# Before: NaiveBookApiView adds up to 3 queries per book
# book.author                         -> SELECT author
# book.reviews.count()                -> SELECT COUNT(*)
# book.reviews.aggregate(Avg(...))    -> SELECT AVG(...)
# Total: pagination count + books + 3 x 20 = 62 queries

# After: BookApiView
Book.objects.select_related("author").annotate(
    reviews_count=Count("reviews"),
    avg_rating=Avg("reviews__rating"),
)
# 1) SELECT COUNT(*) for pagination
# 2) SELECT books with author JOIN and COUNT/AVG in one GROUP BY query
```

### How It Is Tested

`Book/tests.py` fixes the exact query count with `assertNumQueries`. A query regression causes the test to fail whether queries increase or decrease unexpectedly.

Test data contains 30 books in four groups: average 4.67, average 4.00 (the `min_rating=4` boundary), average 2.00, and no reviews (`null`).

| Test | What It Verifies |
|---|---|
| `test_optimized_list_queries` | `GET /api/books/` executes exactly **2 queries** |
| `test_naive_list_queries` | `NaiveBookApiView` returns the same data without optimizations in exactly **62 queries** |
| `test_min_rating_filters_by_aggregate` | `?min_rating=4` returns 20 books, includes the 4.00 boundary, and uses **2 queries** |
| `test_max_rating_excludes_books_without_reviews` | `?max_rating=3` returns only 2.00 averages and excludes `null` ratings |
| `test_ordering_by_avg_rating_desc_nulls_last` | `?ordering=-avg_rating` is descending and places `null` last in **2 queries** |
| `test_ordering_by_avg_rating_asc_nulls_last` | `?ordering=avg_rating` is ascending and places `null` last |
| `test_ordering_is_stable_across_pages` | All 30 books appear exactly once across pages |

`Review/tests.py` covers the rating database constraint.

`NaiveBookApiView` is intentionally not registered in `urls.py`: the slow endpoint should not be publicly accessible. Tests invoke it directly through `APIRequestFactory`.

```bash
python manage.py test Book Review -v 2
```

## Data Integrity: Ratings from 1 to 5

`MinValueValidator` and `MaxValueValidator` run in serializers and `full_clean()`. `bulk_create()` (used by `seed_books`), `.update()`, and raw SQL bypass these validators.

The rating limit is therefore enforced in PostgreSQL with a database constraint in `Review/migrations/0002_review_rating_check.py`:

```python
class Meta:
    constraints = [
        models.CheckConstraint(
            condition=models.Q(rating__gte=1, rating__lte=5),
            name="review_rating_between_1_and_5",
        ),
    ]
```

```sql
ALTER TABLE "Review_review" ADD CONSTRAINT "review_rating_between_1_and_5"
    CHECK (("rating" >= 1 AND "rating" <= 5));
```

The tests in `Review/tests.py` verify that `bulk_create(rating=0|6)` and `.update(rating=10)` raise `IntegrityError`, while ratings 1 and 5 are accepted.

## Load Testing with Locust

```bash
cd library
locust -f locustfile.py --host http://localhost:8000
# UI: http://localhost:8089
```

> `one_book` requests random IDs in the range configured in `locustfile.py`. After rerunning `seed_books`, IDs may change, so update the range to match the current data.
