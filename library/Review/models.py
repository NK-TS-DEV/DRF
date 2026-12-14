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



    def __str__(self):
        return f"{self.book} - {self.rating}"