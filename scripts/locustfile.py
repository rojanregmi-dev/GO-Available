from locust import HttpUser, between, task


class Reader(HttpUser):
    wait_time = between(0.05, 0.15)

    @task
    def feed(self):
        self.client.get("/api/v1/discovery/feed?period=NOW", name="feed")

    @task
    def nearby(self):
        self.client.get(
            "/api/v1/discovery/nearby?period=NOW&latitude=29.88&longitude=-97.94&radius_meters=5000",
            name="nearby",
        )
