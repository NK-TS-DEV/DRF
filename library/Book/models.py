from django.db import models


class Book(models.Model):
    title = models.CharField(max_length=100, verbose_name="Title of book")
    publish_date = models.DateField(verbose_name="Publish date", blank=True, null=True)
    author = models.ForeignKey(
        "authors.Author",
        on_delete=models.CASCADE,
        related_name="books",
        verbose_name="Author")


    def __str__(self):
        return f"{self.title}, {self.publish_date}"

