"""
NeuraChat Load Tests
Locust load testing scenarios for chat, auth, and document endpoints.

Run with:
    locust -f tests/load/locustfile.py --host=http://localhost:8000 --users=50 --spawn-rate=5
    locust -f tests/load/locustfile.py --host=http://localhost:8000 --headless --run-time=60s
"""

import json
import random
import uuid
from locust import HttpUser, SequentialTaskSet, TaskSet, between, task, events


# ─── Test Data ────────────────────────────────────────────────────────────────

SAMPLE_MESSAGES = [
    "Explain the concept of machine learning in simple terms.",
    "What are the key differences between SQL and NoSQL databases?",
    "How does RAG (Retrieval-Augmented Generation) work?",
    "Write a Python function to calculate fibonacci numbers.",
    "What is the CAP theorem in distributed systems?",
    "Explain how transformer models work.",
    "What are microservices and when should I use them?",
    "How do I implement JWT authentication in FastAPI?",
    "What is the difference between supervised and unsupervised learning?",
    "Explain vector embeddings and their use in AI applications.",
]


# ─── Task Sets ────────────────────────────────────────────────────────────────

class AuthTaskSet(SequentialTaskSet):
    """Tests authentication flow."""

    @task
    def register_and_login(self):
        email = f"loadtest_{uuid.uuid4().hex[:8]}@test.com"
        password = "LoadTest1"

        # Register
        with self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "username": f"user_{uuid.uuid4().hex[:6]}", "password": password},
            catch_response=True,
            name="POST /auth/register",
        ) as resp:
            if resp.status_code == 201:
                tokens = resp.json()
                self.user.token = tokens["access_token"]
                resp.success()
            else:
                resp.failure(f"Registration failed: {resp.status_code}")

        # Login
        with self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            catch_response=True,
            name="POST /auth/login",
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"Login failed: {resp.status_code}")

        self.interrupt()


class ConversationTaskSet(TaskSet):
    """Tests conversation CRUD under load."""

    def on_start(self):
        self._conversation_ids = []

    @task(3)
    def create_conversation(self):
        with self.client.post(
            "/api/v1/conversations/",
            json={"title": f"Load Test Conv {random.randint(1, 1000)}", "model": "gpt-4o"},
            headers={"Authorization": f"Bearer {self.user.token}"},
            catch_response=True,
            name="POST /conversations",
        ) as resp:
            if resp.status_code == 201:
                self._conversation_ids.append(resp.json()["id"])
                resp.success()

    @task(5)
    def list_conversations(self):
        self.client.get(
            "/api/v1/conversations/?page=1&page_size=20",
            headers={"Authorization": f"Bearer {self.user.token}"},
            name="GET /conversations",
        )

    @task(2)
    def get_conversation(self):
        if not self._conversation_ids:
            return
        conv_id = random.choice(self._conversation_ids)
        self.client.get(
            f"/api/v1/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {self.user.token}"},
            name="GET /conversations/:id",
        )

    @task(1)
    def memory_search(self):
        self.client.post(
            "/api/v1/memory/search",
            json={"query": random.choice(SAMPLE_MESSAGES)[:50], "top_k": 5},
            headers={"Authorization": f"Bearer {self.user.token}"},
            name="POST /memory/search",
        )

    @task(1)
    def analytics(self):
        self.client.get(
            "/api/v1/analytics/usage?period=7d",
            headers={"Authorization": f"Bearer {self.user.token}"},
            name="GET /analytics/usage",
        )


# ─── User Classes ─────────────────────────────────────────────────────────────

class NewUser(HttpUser):
    """Simulates a brand-new user registering and exploring."""
    tasks = [AuthTaskSet]
    wait_time = between(1, 3)
    weight = 2


class ActiveUser(HttpUser):
    """Simulates an active user managing conversations."""
    tasks = [ConversationTaskSet]
    wait_time = between(0.5, 2)
    weight = 8
    token: str = ""

    def on_start(self):
        """Register and get a token before running tasks."""
        email = f"active_{uuid.uuid4().hex[:8]}@load.test"
        resp = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "username": f"active_{uuid.uuid4().hex[:6]}",
                "password": "LoadTest1",
            },
        )
        if resp.status_code == 201:
            self.token = resp.json()["access_token"]
        else:
            # Try login with existing
            resp = self.client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "LoadTest1"},
            )
            if resp.status_code == 200:
                self.token = resp.json()["access_token"]


class HealthCheckUser(HttpUser):
    """Simulates monitoring/health checks."""
    wait_time = between(0.1, 0.5)
    weight = 1

    @task
    def health(self):
        self.client.get("/health", name="GET /health")

    @task
    def ready(self):
        self.client.get("/ready", name="GET /ready")


# ─── Event Hooks ─────────────────────────────────────────────────────────────

@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    print("=" * 60)
    print("NeuraChat Load Test Starting")
    print(f"Target: {environment.host}")
    print("=" * 60)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    stats = environment.stats.total
    print("\n" + "=" * 60)
    print("NeuraChat Load Test Complete")
    print(f"Total Requests: {stats.num_requests}")
    print(f"Failures: {stats.num_failures}")
    print(f"Failure Rate: {stats.fail_ratio * 100:.1f}%")
    print(f"Avg Response Time: {stats.avg_response_time:.0f}ms")
    print(f"P95 Response Time: {stats.get_response_time_percentile(0.95):.0f}ms")
    print(f"P99 Response Time: {stats.get_response_time_percentile(0.99):.0f}ms")
    print(f"RPS: {stats.current_rps:.1f}")
    print("=" * 60)
