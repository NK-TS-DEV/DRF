from django.db import models


class Author(models.Model):
    name = models.CharField(max_length=100,verbose_name="Author's Name")
    bio = models.TextField(blank=True, verbose_name="Author's Bio", max_length=5000)

    def __str__(self):
        return self.name


