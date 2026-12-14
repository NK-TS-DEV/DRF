from rest_framework.test import APIRequestFactory, APITestCase

from authors.models import Author
from Book.models import Book
from Book.views import NaiveBookApiView
from Review.models import Review

PAGE_SIZE = 20


class BookListQueriesTest(APITestCase):
    @classmethod
    def setUpTestData(cls):
        authors = Author.objects.bulk_create([Author(name=f"A{i}") for i in range(5)])
        books = Book.objects.bulk_create(
            [Book(title=f"Book {i}", author=authors[i % 5]) for i in range(30)])
        Review.objects.bulk_create(
            [Review(book=b, rating=r) for b in books for r in (3, 4, 5)])

    def test_optimized_list_queries(self):
        """GET /api/books/: ровно 2 запроса — COUNT для пагинации + SELECT с JOIN и агрегатами."""
        with self.assertNumQueries(2):
            response = self.client.get("/api/books/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), PAGE_SIZE)
        first = response.data["results"][0]
        self.assertEqual(first["reviews_count"], 3)
        self.assertEqual(first["avg_rating"], 4.0)

    def test_naive_list_queries(self):
        """Тот же список без оптимизаций: 2 + 3 запроса на каждую книгу (N+1)."""
        request = APIRequestFactory().get("/api/books/")

        with self.assertNumQueries(2 + 3 * PAGE_SIZE):  # 62
            response = NaiveBookApiView.as_view()(request)
            response.render()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), PAGE_SIZE)
        first = response.data["results"][0]
        self.assertEqual(first["reviews_count"], 3)
        self.assertEqual(first["avg_rating"], 4.0)
