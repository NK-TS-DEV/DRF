import django_filters

from Book.models import Book


class BookFilter(django_filters.FilterSet):
    author = django_filters.NumberFilter(field_name="author_id")
    min_rating = django_filters.NumberFilter(field_name="avg_rating", lookup_expr="gte")
    max_rating = django_filters.NumberFilter(field_name="avg_rating", lookup_expr="lte")
    year = django_filters.NumberFilter(field_name="publish_date", lookup_expr="year")

    class Meta:
        model = Book
        fields = []