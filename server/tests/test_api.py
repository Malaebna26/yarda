import os
import tempfile
import unittest

os.environ["SYNC_API_KEY"] = "test-key-" + "x" * 24
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["SYNC_DB"] = _tmp.name

from server.app import app, init_db  # noqa: E402

KEY = {"X-Api-Key": os.environ["SYNC_API_KEY"]}


def sample(race_id="race-001", **over):
    base = {
        "id": race_id, "className": "1 متوسط1", "distance": 50, "date": "2026-12-14T10:00:00Z",
        "results": [
            {"rank": 1, "num": 3, "name": "أحمد علي", "gender": "ذكر", "birth": "01/01/2013", "time": 7.5},
            {"rank": 2, "num": 1, "name": "فاطمة زهراء", "gender": "أنثى", "birth": "02/02/2013", "time": 7.91},
        ],
    }
    base.update(over)
    return base


class _Base(unittest.TestCase):
    def setUp(self):
        import server.app as srv
        srv._hits.clear()
        init_db(os.environ["SYNC_DB"])
        app.config.update(TESTING=True)
        self.c = app.test_client()
        import sqlite3
        conn = sqlite3.connect(os.environ["SYNC_DB"])
        conn.execute("DELETE FROM races"); conn.commit(); conn.close()

class ApiTests(_Base):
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
        self.c.post("/api/races", json=sample("race-a1"), headers=KEY)
        self.c.post("/api/races", json=sample("race-b2", className="3 متوسط2"), headers=KEY)
        all_ = self.c.get("/api/races", headers=KEY).get_json()["races"]
        self.assertEqual(len(all_), 2)
        only = self.c.get("/api/races?class=3%20متوسط2", headers=KEY).get_json()["races"]
        self.assertEqual([r["id"] for r in only], ["race-b2"])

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


class SecurityTests(_Base):
    def test_security_headers(self):
        r = self.c.get("/api/health")
        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(r.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(r.headers.get("Cache-Control"), "no-store")

    def test_invalid_id_format_rejected(self):
        for bad in ["../../etc", "a b c d", "<script>", "x"]:
            r = self.c.post("/api/races", json=sample(bad), headers=KEY)
            self.assertEqual(r.status_code, 400, bad)

    def test_oversized_body_returns_json_413(self):
        big = {"id": "r9", "className": "x" * 300000, "distance": 50, "date": "2026-12-14T10:00:00Z", "results": []}
        r = self.c.post("/api/races", json=big, headers=KEY)
        self.assertEqual(r.status_code, 413)
        self.assertIn("error", r.get_json())

    def test_unknown_route_is_json_404(self):
        r = self.c.get("/api/nope", headers=KEY)
        self.assertEqual(r.status_code, 404)
        self.assertIn("error", r.get_json())

    def test_rate_limit(self):
        import server.app as srv
        srv._hits.clear()
        codes = [self.c.get("/api/health").status_code for _ in range(srv.RATE_LIMIT_PER_MIN + 5)]
        self.assertIn(429, codes)
        srv._hits.clear()

    def test_refuses_weak_key_at_startup(self):
        import subprocess, sys
        env = dict(os.environ, SYNC_API_KEY="short")
        r = subprocess.run([sys.executable, "-c", "import server.app"], env=env,
                           capture_output=True, text=True, cwd=os.getcwd())
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("SYNC_API_KEY", r.stderr)


class ProxyTests(unittest.TestCase):
    """يمر الطلب عبر عميل HTTP كامل ليصل إلى طبقة ProxyFix (WSGI)."""
    CODE = (
        "import os\n"
        "from server.app import app\n"
        "from flask import request\n"
        "@app.get('/whoami')\n"
        "def _w():\n"
        "    return request.remote_addr\n"
        "c = app.test_client()\n"
        "r = c.get('/whoami', headers={'X-Forwarded-For': '203.0.113.7', 'X-Api-Key': os.environ['SYNC_API_KEY']}, environ_base={'REMOTE_ADDR': '10.0.0.1'})\n"
        "print(r.get_data(as_text=True))\n"
    )

    def _run(self, trust):
        import subprocess, sys
        env = {k: v for k, v in os.environ.items() if k != "SYNC_TRUST_PROXY"}
        if trust:
            env["SYNC_TRUST_PROXY"] = "1"
        r = subprocess.run([sys.executable, "-c", self.CODE], env=env, capture_output=True, text=True, cwd=os.getcwd())
        return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr

    def test_trust_proxy_uses_forwarded_client_ip(self):
        self.assertEqual(self._run(True), "203.0.113.7")

    def test_without_proxy_flag_ignores_forwarded_header(self):
        self.assertEqual(self._run(False), "10.0.0.1")


if __name__ == "__main__":
    unittest.main()
