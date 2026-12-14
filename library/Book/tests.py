from rest_framework.test import APIRequestFactory, APITestCase

from authors.models import Author
from Book.models import Book
from Book.views import NaiveBookApiView
from Review.models import Review

PAGE_SIZE = 20
URL = "/api/books/"

# 30 книг, 4 группы — чтобы фильтры и сортировка действительно что-то отсекали:
#   книги  0–9  : отзывы (5, 5, 4) → avg 4.67
#   книги 10–19 : отзывы (3, 4, 5) → avg 4.00   (граница для min_rating=4)
#   книги 20–24 : отзывы (1, 2, 3) → avg 2.00
#   книги 25–29 : без отзывов      → avg NULL
GROUPS = [
    (range(0, 10), (5, 5, 4)),
    (range(10, 20), (3, 4, 5)),
    (range(20, 25), (1, 2, 3)),
    (range(25, 30), ()),
]


class BookListTestData(APITestCase):
    @classmethod
    def setUpTestData(cls):
        authors = Author.objects.bulk_create([Author(name=f"A{i}") for i in range(5)])
        books = Book.objects.bulk_create(
            [Book(title=f"Book {i}", author=authors[i % 5]) for i in range(30)])
        Review.objects.bulk_create(
            [Review(book=books[i], rating=r) for ids, ratings in GROUPS for i in ids for r in ratings])
        cls.books = books

    def get_all_pages(self, params):
        """Собирает results со всех страниц."""
        results, page = [], 1
        while True:
            response = self.client.get(URL, {**params, "page": page})
            self.assertEqual(response.status_code, 200)
            results += response.data["results"]
            if response.data["next"] is None:
                return results
            page += 1


class BookListQueriesTest(BookListTestData):
    def test_optimized_list_queries(self):
        """GET /api/books/: ровно 2 запроса — COUNT для пагинации + SELECT с JOIN и агрегатами."""
        with self.assertNumQueries(2):
            response = self.client.get(URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), PAGE_SIZE)
        first = response.data["results"][0]
        self.assertEqual(first["reviews_count"], 3)
        self.assertAlmostEqual(first["avg_rating"], 14 / 3)

    def test_naive_list_queries(self):
        """Тот же список без оптимизаций: 2 + 3 запроса на каждую книгу (N+1)."""
        request = APIRequestFactory().get(URL)

        with self.assertNumQueries(2 + 3 * PAGE_SIZE):  # 62
            response = NaiveBookApiView.as_view()(request)
            response.render()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), PAGE_SIZE)
        first = response.data["results"][0]
        self.assertEqual(first["reviews_count"], 3)
        self.assertAlmostEqual(first["avg_rating"], 14 / 3)


class BookFilterTest(BookListTestData):
    def test_min_rating_filters_by_aggregate(self):
        """?min_rating=4 → HAVING AVG(rating) >= 4: только группы 4.67 и 4.00, запросов всё так же 2."""
        with self.assertNumQueries(2):
            response = self.client.get(URL, {"min_rating": 4})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 20)  # граница 4.00 включена (gte)
        ratings = [b["avg_rating"] for b in response.data["results"]]
        self.assertTrue(all(r is not None and r >= 4 for r in ratings), ratings)

    def test_max_rating_excludes_books_without_reviews(self):
        """?max_rating=3 → только avg 2.00. NULL <= 3 в SQL не true, книги без отзывов не попадают."""
        response = self.client.get(URL, {"max_rating": 3})

        self.assertEqual(response.data["count"], 5)
        self.assertTrue(all(b["avg_rating"] == 2.0 for b in response.data["results"]))


class BookOrderingTest(BookListTestData):
    def test_ordering_by_avg_rating_desc_nulls_last(self):
        """?ordering=-avg_rating: по убыванию, книги без отзывов (NULL) — в самом конце, 2 запроса."""
        with self.assertNumQueries(2):
            response = self.client.get(URL, {"ordering": "-avg_rating"})

        first_page = [b["avg_rating"] for b in response.data["results"]]
        self.assertAlmostEqual(first_page[0], 14 / 3)  # в топе лучшие, а не NULL
        self.assertNotIn(None, first_page)

        ratings = [b["avg_rating"] for b in self.get_all_pages({"ordering": "-avg_rating"})]
        rated = [r for r in ratings if r is not None]
        self.assertEqual(ratings, rated + [None] * 5)  # все NULL строго в хвосте
        self.assertEqual(rated, sorted(rated, reverse=True))

    def test_ordering_by_avg_rating_asc_nulls_last(self):
        """?ordering=avg_rating: по возрастанию, NULL тоже в конце, а не в начале."""
        ratings = [b["avg_rating"] for b in self.get_all_pages({"ordering": "avg_rating"})]
        rated = [r for r in ratings if r is not None]
        self.assertEqual(ratings, rated + [None] * 5)
        self.assertEqual(rated, sorted(rated))

    def test_ordering_is_stable_across_pages(self):
        """У многих книг одинаковый рейтинг — тай-брейкер по id не даёт дублей и пропусков между страницами."""
        ids = [b["id"] for b in self.get_all_pages({"ordering": "-avg_rating"})]
        self.assertEqual(len(ids), 30)
        self.assertEqual(len(set(ids)), 30)
