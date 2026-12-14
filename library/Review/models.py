from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator



class Review(models.Model):
    book = models.ForeignKey("Book.Book",
                             on_delete=models.CASCADE,
                             related_name="reviews",
                             verbose_name="Book")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Rating")
    created = models.DateTimeField(auto_now_add=True, verbose_name="Created")

    class Meta:
        constraints = [
            # Валидаторы работают только в full_clean()/сериализаторах.
            # bulk_create(), .update() и сырой SQL их обходят — CHECK в БД ловит всё.
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_between_1_and_5",
            ),
        ]

    def __str__(self):
        return f"{self.book} - {self.rating}"