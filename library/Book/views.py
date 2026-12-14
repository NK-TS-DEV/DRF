from django.db.models import Count, Avg
from django.shortcuts import render
from rest_framework import generics
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter, SearchFilter
from Book.filter import BookFilter
from Book.models import Book
from Book.serializers import BookSerializer


class BookApiView(generics.ListAPIView):
    queryset = Book.objects.select_related("author").annotate(
        reviews_count=Count("reviews"),
        avg_rating=Avg("reviews__rating"),
    )
    serializer_class = BookSerializer

    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = BookFilter
    search_fields = ["title"]
    ordering_fields = ["title", "publish_date", "reviews_count", "avg_rating"]
    ordering = ["id"]

class BookDetailApiView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Book.objects.select_related("author").annotate(
        reviews_count=Count("reviews"),
        avg_rating=Avg("reviews__rating"),
    )
    serializer_class = BookSerializer