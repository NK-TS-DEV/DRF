import django_filters
from django.db.models import F
from rest_framework.filters import OrderingFilter

from Book.models import Book


class NullsLastOrderingFilter(OrderingFilter):
    """OrderingFilter, у которого NULL всегда в конце — и при ASC, и при DESC.

    В Postgres по умолчанию NULL «больше» любого значения, поэтому при
    ?ordering=-avg_rating книги без отзывов (avg_rating = NULL) оказались бы в топе.

    Плюс в конец всегда добавляется "id" как тай-брейкер: у многих книг одинаковый
    avg_rating, а без уникального ключа порядок равных строк не определён и
    пагинация может показывать одну книгу на двух страницах.
    """

    def filter_queryset(self, request, queryset, view):
        ordering = self.get_ordering(request, queryset, view)
        if not ordering:
            return queryset

        expressions = []
        for field in ordering:
            name = field.lstrip("-")
            expr = F(name)
            expressions.append(
                expr.desc(nulls_last=True) if field.startswith("-") else expr.asc(nulls_last=True)
            )
            if name in ("id", "pk"):
                break
        else:
            expressions.append(F("id").asc())

        return queryset.order_by(*expressions)


class BookFilter(django_filters.FilterSet):
    author = django_filters.NumberFilter(field_name="author_id")
    min_rating = django_filters.NumberFilter(field_name="avg_rating", lookup_expr="gte")
    max_rating = django_filters.NumberFilter(field_name="avg_rating", lookup_expr="lte")
    year = django_filters.NumberFilter(field_name="publish_date", lookup_expr="year")

    class Meta:
        model = Book
        fields = []