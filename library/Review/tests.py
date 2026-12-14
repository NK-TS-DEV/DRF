from django.db import IntegrityError, transaction
from django.test import TestCase

from authors.models import Author
from Book.models import Book
from Review.models import Review


class ReviewRatingConstraintTest(TestCase):
    """CHECK (rating BETWEEN 1 AND 5) в БД ловит то, что обходит валидаторы модели."""

    @classmethod
    def setUpTestData(cls):
        author = Author.objects.create(name="A")
        cls.book = Book.objects.create(title="B", author=author)

    def assert_rejected(self, action):
        # IntegrityError ломает текущую транзакцию — изолируем её в savepoint.
        with self.assertRaises(IntegrityError), transaction.atomic():
            action()

    def test_bulk_create_out_of_range_rejected(self):
        for bad in (0, 6):
            with self.subTest(rating=bad):
                self.assert_rejected(lambda: Review.objects.bulk_create([Review(book=self.book, rating=bad)]))

    def test_update_out_of_range_rejected(self):
        review = Review.objects.create(book=self.book, rating=3)
        self.assert_rejected(lambda: Review.objects.filter(pk=review.pk).update(rating=10))

    def test_boundaries_allowed(self):
        Review.objects.bulk_create([Review(book=self.book, rating=r) for r in (1, 5)])
        self.assertEqual(Review.objects.count(), 2)
