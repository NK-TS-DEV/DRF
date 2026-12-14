import random
from locust import HttpUser, task, between

class Reader(HttpUser):
    wait_time = between(1, 3)          # пользователь думает 1–3 с между кликами

    @task(3)                           # чаще всего листают список
    def books(self):
        self.client.get(f"/api/books/?page={random.randint(1, 100)}",
                        name="/api/books/?page")

    @task(1)
    def filter_top(self):
        self.client.get("/api/books/?min_rating=4&ordering=-avg_rating",
                        name="/api/books/ top")

    @task(1)
    def one_book(self):
        self.client.get(f"/api/books/{random.randint(10008, 12007)}/", name="/api/books/{id}/")