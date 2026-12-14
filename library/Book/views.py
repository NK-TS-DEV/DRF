from django.db.models import Count, Avg
from django.shortcuts import render
from rest_framework import generics

from Book.models import Book
from Book.serializers import BookSerializer


# Create your views here.


class BookApiView(generics.ListAPIView):
    queryset = Book.objects.select_related("author").annotate(
    reviews_count=Count("reviews"),
    avg_rating=Avg("reviews__rating"),
)
    serializer_class = BookSerializer
    print(queryset.query)


class BookDetailApiView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Book.objects.select_related("author").annotate(
        reviews_count=Count("reviews"),
        avg_rating=Avg("reviews__rating"),
    )
    serializer_class = BookSerializer