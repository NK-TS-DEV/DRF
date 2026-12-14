from django.db.models import Avg
from rest_framework import serializers

from Book.models import Book
from authors.serializers import AuthorSerializer


class BookSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)
    reviews_count = serializers.IntegerField(read_only=True)
    avg_rating = serializers.FloatField(read_only=True)

    class Meta:
        model = Book
        fields = ["id", "title", "publish_date", "author",
                  "reviews_count", "avg_rating"]


class NaiveBookSerializer(serializers.ModelSerializer):
    """Тот же ответ, что у BookSerializer, но без оптимизаций — только для замера «до».

    Каждая книга даёт 3 доп. запроса: author (ленивый FK), COUNT и AVG по отзывам.
    """
    author = AuthorSerializer(read_only=True)
    reviews_count = serializers.SerializerMethodField()
    avg_rating = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = ["id", "title", "publish_date", "author",
                  "reviews_count", "avg_rating"]

    def get_reviews_count(self, obj):
        return obj.reviews.count()

    def get_avg_rating(self, obj):
        return obj.reviews.aggregate(avg=Avg("rating"))["avg"]