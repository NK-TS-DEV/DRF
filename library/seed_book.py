"""
Заполнение БД: 100 авторов, 2000 книг, 10 000 отзывов.
Сравнение наивного и оптимизированного способа.

Результаты (Postgres, docker-compose):
    naive      — 12 100 запросов, ~25 с   (create() на каждую запись)
    optimized  —    ~13 запросов, <1 с    (bulk_create + atomic)
"""
import os, random, time
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "library.settings")
django.setup()

from django.db import connection, transaction
from authors.models import Author
from Book.models import Book
from Review.models import Review

AUTHORS, BOOKS, REVIEWS = 100, 2000, 10_000


def clear():
    """Удаляем старые данные, чтобы каждый запуск начинался с нуля."""
    Review.objects.all().delete()
    Book.objects.all().delete()
    Author.objects.all().delete()


def naive():
    """Каждый create() — отдельный INSERT + COMMIT → ~12 100 запросов."""
    authors = [Author.objects.create(name=f"Автор {i}") for i in range(AUTHORS)]
    books = [Book.objects.create(title=f"Книга {i}", author=random.choice(authors))
             for i in range(BOOKS)]
    for _ in range(REVIEWS):
        Review.objects.create(book=random.choice(books), rating=random.randint(1, 5))


def optimized():
    """Объекты собираем в памяти, вставляем пачками по 1000 в одной транзакции."""
    with transaction.atomic():
        authors = Author.objects.bulk_create(
            [Author(name=f"Автор {i}") for i in range(AUTHORS)])
        books = Book.objects.bulk_create(
            [Book(title=f"Книга {i}", author=random.choice(authors)) for i in range(BOOKS)],
            batch_size=1000)
        Review.objects.bulk_create(
            [Review(book=random.choice(books), rating=random.randint(1, 5))
             for _ in range(REVIEWS)],
            batch_size=1000)


def measure(func):
    """Запускает func и возвращает (число SQL-запросов, секунды)."""
    count = 0

    def counter(execute, sql, params, many, context):
        nonlocal count
        count += 1
        print(f"[{count}] {sql[:120]}")
        return execute(sql, params, many, context)

    clear()
    start = time.perf_counter()
    with connection.execute_wrapper(counter):
        func()
    return count, time.perf_counter() - start


if __name__ == "__main__":
    results = {}
    for name, func in [("naive", naive), ("optimized", optimized)]:
        print(f"→ {name}...")
        results[name] = measure(func)

    print("\n" + "=" * 40)
    print(f"{'режим':<12}{'запросов':>12}{'секунд':>12}")
    print("-" * 40)
    for name, (q, s) in results.items():
        print(f"{name:<12}{q:>12}{s:>12.2f}")
    print("=" * 40)

    (nq, ns), (oq, os_) = results["naive"], results["optimized"]
    print(f"Запросов меньше в {nq / oq:.0f} раз, быстрее в {ns / os_:.0f} раз")
    print(f"В БД: авторов={Author.objects.count()}, книг={Book.objects.count()}, "
          f"отзывов={Review.objects.count()}")