import os
import tempfile
import unittest

os.environ["SYNC_API_KEY"] = "test-key-123"
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["SYNC_DB"] = _tmp.name

from server.app import app, init_db  # noqa: E402

KEY = {"X-Api-Key": "test-key-123"}


def sample(race_id="r1", **over):
    base = {
        "id": race_id, "className": "1 متوسط1", "distance": 50, "date": "2026-12-14T10:00:00Z",
        "results": [
            {"rank": 1, "num": 3, "name": "أحمد علي", "gender": "ذكر", "birth": "01/01/2013", "time": 7.5},
            {"rank": 2, "num": 1, "name": "فاطمة زهراء", "gender": "أنثى", "birth": "02/02/2013", "time": 7.91},
        ],
    }
    base.update(over)
    return base


class ApiTests(unittest.TestCase):
    def setUp(self):
        init_db(os.environ["SYNC_DB"])
        app.config.update(TESTING=True)
        self.c = app.test_client()
        import sqlite3
        conn = sqlite3.connect(os.environ["SYNC_DB"])
        conn.execute("DELETE FROM races"); conn.commit(); conn.close()

    def test_health_is_public(self):
        self.assertEqual(self.c.get("/api/health").status_code, 200)

    def test_requires_key(self):
        self.assertEqual(self.c.post("/api/races", json=sample()).status_code, 401)
        self.assertEqual(self.c.post("/api/races", json=sample(), headers={"X-Api-Key": "wrong"}).status_code, 401)

    def test_create_and_idempotent(self):
        r = self.c.post("/api/races", json=sample(), headers=KEY)
        self.assertEqual(r.status_code, 201)
        r2 = self.c.post("/api/races", json=sample(), headers=KEY)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["status"], "duplicate")

    def test_list_and_filter(self):
        self.c.post("/api/races", json=sample("a"), headers=KEY)
        self.c.post("/api/races", json=sample("b", className="3 متوسط2"), headers=KEY)
        all_ = self.c.get("/api/races", headers=KEY).get_json()["races"]
        self.assertEqual(len(all_), 2)
        only = self.c.get("/api/races?class=3%20متوسط2", headers=KEY).get_json()["races"]
        self.assertEqual([r["id"] for r in only], ["b"])

    def test_rejects_bad_input(self):
        bad_cases = [
            sample(distance=5),
            sample(distance="50"),
            sample(date="not-a-date"),
            sample(id=""),
            sample(results=[{"time": -1, "name": "x"}]),
            sample(results=[{"time": 5, "name": "x" * 500}]),
        ]
        for body in bad_cases:
            r = self.c.post("/api/races", json=body, headers=KEY)
            self.assertEqual(r.status_code, 400, body)

    def test_cors_only_for_allowed_origins(self):
        ok = self.c.get("/api/health", headers={"Origin": "https://localhost"})
        self.assertEqual(ok.headers.get("Access-Control-Allow-Origin"), "https://localhost")
        bad = self.c.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(bad.headers.get("Access-Control-Allow-Origin"))
        pre = self.c.open("/api/races", method="OPTIONS", headers={"Origin": "https://localhost"})
        self.assertEqual(pre.status_code, 204)

    def test_rejects_non_json(self):
        r = self.c.post("/api/races", data="x", headers=KEY, content_type="text/plain")
        self.assertEqual(r.status_code, 415)


if __name__ == "__main__":
    unittest.main()
