from django.test import TestCase
from django.db import connection
from django.db.models import Avg
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from authors.models import Author
from Book.models import Book
from Review.models import Review


class BookListQueriesTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        authors = Author.objects.bulk_create([Author(name=f"A{i}") for i in range(5)])
        books = Book.objects.bulk_create(
            [Book(title=f"Book {i}", author=authors[i % 5]) for i in range(30)])
        Review.objects.bulk_create(
            [Review(book=b, rating=r) for b in books for r in (3, 4, 5)])

    def test_optimized_list_max_3_queries(self):
        """Оптимизированный эндпоинт: ≤ 3 запроса на страницу из 20 книг."""
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get("/api/v1/booklist")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 20)
        print(f"\noptimized: {len(ctx)} запросов")
        self.assertLessEqual(len(ctx), 3)

    def test_naive_version_makes_40_plus_queries(self):
        with CaptureQueriesContext(connection) as ctx:
            for book in Book.objects.all()[:20]:
                book.author.name                                   # +1 запрос
                book.reviews.count()                               # +1
                book.reviews.aggregate(Avg("rating"))              # +1

        print(f"naive: {len(ctx)} запросов")
        self.assertGreater(len(ctx), 40)