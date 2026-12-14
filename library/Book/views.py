from django.db.models import Count, Avg
from django.shortcuts import render
from rest_framework import generics
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter
from Book.filter import BookFilter, NullsLastOrderingFilter
from Book.models import Book
from Book.serializers import BookSerializer, NaiveBookSerializer


class BookApiView(generics.ListAPIView):
    queryset = Book.objects.select_related("author").annotate(
        reviews_count=Count("reviews"),
        avg_rating=Avg("reviews__rating"),
    )
    serializer_class = BookSerializer

    filter_backends = [DjangoFilterBackend, SearchFilter, NullsLastOrderingFilter]
    filterset_class = BookFilter
    search_fields = ["title"]
    ordering_fields = ["title", "publish_date", "reviews_count", "avg_rating"]
    ordering = ["id"]

class NaiveBookApiView(generics.ListAPIView):
    """Список без select_related/annotate — эталон «до» для README и тестов.

    Намеренно НЕ подключён в urls.py: медленный эндпоинт не должен торчать наружу.
    Тесты вызывают его напрямую через APIRequestFactory.
    """
    queryset = Book.objects.order_by("id")
    serializer_class = NaiveBookSerializer
    filter_backends = []


class BookDetailApiView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Book.objects.select_related("author").annotate(
        reviews_count=Count("reviews"),
        avg_rating=Avg("reviews__rating"),
    )
    serializer_class = BookSerializer