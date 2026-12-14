import random, time
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from authors.models import Author
from Book.models import Book
from Review.models import Review

AUTHORS, BOOKS, REVIEWS = 100, 2000, 10_000


class Command(BaseCommand):
    help = "Создаёт 2000 книг и 10000 отзывов: --mode naive | optimized"

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["naive", "optimized"], default="optimized")

    def handle(self, *args, **opts):
        Review.objects.all().delete(); Book.objects.all().delete(); Author.objects.all().delete()

        count = 0
        def counter(execute, sql, params, many, context):
            nonlocal count
            count += 1
            return execute(sql, params, many, context)

        start = time.perf_counter()
        with connection.execute_wrapper(counter):
            getattr(self, opts["mode"])()
        self.stdout.write(self.style.SUCCESS(
            f"{opts['mode']}: {count} запросов, {time.perf_counter() - start:.2f} с"))

    def naive(self):
        authors = [Author.objects.create(name=f"Автор {i}") for i in range(AUTHORS)]
        books = [Book.objects.create(title=f"Книга {i}", author=random.choice(authors))
                 for i in range(BOOKS)]
        for _ in range(REVIEWS):
            Review.objects.create(book=random.choice(books), rating=random.randint(1, 5))

    def optimized(self):
        with transaction.atomic():
            authors = Author.objects.bulk_create([Author(name=f"Автор {i}") for i in range(AUTHORS)])
            books = Book.objects.bulk_create(
                [Book(title=f"Книга {i}", author=random.choice(authors)) for i in range(BOOKS)],
                batch_size=1000)
            Review.objects.bulk_create(
                [Review(book=random.choice(books), rating=random.randint(1, 5)) for _ in range(REVIEWS)],
                batch_size=1000)