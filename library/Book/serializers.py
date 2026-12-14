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