import random
from locust import HttpUser, task, between

class Reader(HttpUser):
    wait_time = between(1, 3)          # пользователь думает 1–3 с между кликами

    @task(3)                           # чаще всего листают список
    def books(self):
        self.client.get(f"/api/v1/booklist?page={random.randint(1, 100)}",
                        name="/booklist?page")

    @task(1)
    def filter_top(self):
        self.client.get("/api/v1/booklist?min_rating=4&ordering=-avg_rating",
                        name="/booklist top")

    @task(1)
    def one_book(self):
        self.client.get(f"/api/v1/book/{random.randint(10008, 12007)}/", name="/book/id")