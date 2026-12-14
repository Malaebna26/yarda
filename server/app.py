"""ChronoSprint sync server: يستقبل نتائج السباقات من الأساتذة ويحفظها في SQLite.

التشغيل:
    export SYNC_API_KEY="مفتاح-طويل-لا-يقل-عن-24-حرفا"
    export SYNC_DB="/var/lib/chronosprint/data.db"          # اختياري
    export SYNC_CORS_ORIGINS="https://localhost"           # اختياري
    flask --app server.app run --port 8000
"""
import hmac
import json
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from flask import Flask, g, jsonify, request

MAX_BODY = 256 * 1024
MAX_RESULTS = 200
MIN_KEY_LEN = 24
RATE_LIMIT_PER_MIN = 60          # لكل عنوان IP
ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")

_expected_key = os.environ.get("SYNC_API_KEY", "")
if len(_expected_key) < MIN_KEY_LEN:
    raise RuntimeError(f"SYNC_API_KEY مطلوب ويجب أن يكون {MIN_KEY_LEN} حرفا على الأقل")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY

# خلف وكيل عكسي (Nginx...): نقرأ عنوان المستخدم الحقيقي من X-Forwarded-For
# فعّل هذا فقط إذا كان الوكيل الوحيد الذي يصل إلى الخادم، وإلا يمكن تزييف العنوان.
if os.environ.get("SYNC_TRUST_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config["JSON_SORT_KEYS"] = False

_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def _db_path():
    return os.environ.get("SYNC_DB", "chronosprint.db")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(_db_path())
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path=None):
    conn = sqlite3.connect(path or _db_path())
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS races (
            id TEXT PRIMARY KEY,
            class_name TEXT NOT NULL,
            distance INTEGER NOT NULL,
            race_date TEXT NOT NULL,
            received_at TEXT NOT NULL,
            payload TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_races_class ON races(class_name, race_date);
        """
    )
    conn.commit()
    conn.close()


def _allowed_origins():
    raw = os.environ.get("SYNC_CORS_ORIGINS", "https://localhost,capacitor://localhost")
    return {o.strip() for o in raw.split(",") if o.strip()}


def _rate_limited(ip):
    """نافذة منزلقة: RATE_LIMIT_PER_MIN طلبا في الدقيقة لكل عنوان."""
    now = time.monotonic()
    with _hits_lock:
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT_PER_MIN:
            return True
        q.append(now)
        return False


def _api_key_ok():
    given = request.headers.get("X-Api-Key", "")
    return hmac.compare_digest(given.encode("utf-8"), _expected_key.encode("utf-8"))


@app.before_request
def guard():
    if request.method == "OPTIONS":                      # preflight من المتصفح: بلا مفتاح
        return ("", 204)
    if _rate_limited(request.remote_addr or "unknown"):
        return jsonify(error="طلبات كثيرة، حاول لاحقا"), 429
    if request.path == "/api/health":
        return None
    if not _api_key_ok():
        return jsonify(error="unauthorized"), 401
    return None


@app.after_request
def secure_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    origin = request.headers.get("Origin", "")
    if origin and origin in _allowed_origins():
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Api-Key"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.errorhandler(404)
def _nf(_e):
    return jsonify(error="غير موجود"), 404


@app.errorhandler(405)
def _mna(_e):
    return jsonify(error="الطريقة غير مسموحة"), 405


@app.errorhandler(413)
def _too_big(_e):
    return jsonify(error="حجم الطلب كبير جدا"), 413


@app.errorhandler(500)
def _server_error(_e):
    return jsonify(error="خطأ داخلي"), 500


def _str(v, name, max_len, required=True):
    if v is None or v == "":
        if required:
            raise ValueError(f"{name} مطلوب")
        return ""
    if not isinstance(v, str):
        raise ValueError(f"{name} يجب أن يكون نصا")
    v = v.strip()
    if len(v) > max_len:
        raise ValueError(f"{name} طويل جدا")
    return v


def validate_race(data):
    """يتحقق من السباق ويعيد نسخة نظيفة منه، أو يرفع ValueError برسالة واضحة."""
    if not isinstance(data, dict):
        raise ValueError("الجسم يجب أن يكون كائن JSON")
    race_id = _str(data.get("id"), "id", 64)
    if not ID_RE.match(race_id):
        raise ValueError("id يجب أن يحتوي حروفا وأرقاما و - و _ فقط")
    class_name = _str(data.get("className"), "className", 120)
    distance = data.get("distance")
    if not isinstance(distance, int) or isinstance(distance, bool) or not 10 <= distance <= 1000:
        raise ValueError("distance يجب أن يكون عددا صحيحا بين 10 و 1000")
    date = _str(data.get("date"), "date", 40)
    try:
        datetime.fromisoformat(date.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("date غير صالح (ISO 8601)")
    results = data.get("results")
    if not isinstance(results, list) or len(results) > MAX_RESULTS:
        raise ValueError(f"results قائمة من 0 إلى {MAX_RESULTS} عنصرا")
    clean = []
    for r in results:
        if not isinstance(r, dict):
            raise ValueError("كل نتيجة يجب أن تكون كائنا")
        t = r.get("time")
        if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 < t < 3600:
            raise ValueError("الزمن غير صالح")
        clean.append({
            "rank": int(r.get("rank") or 0),
            "num": int(r.get("num") or 0),
            "name": _str(r.get("name"), "name", 120),
            "gender": _str(r.get("gender"), "gender", 10, required=False),
            "birth": _str(r.get("birth"), "birth", 20, required=False),
            "time": round(float(t), 2),
        })
    return {"id": race_id, "className": class_name, "distance": distance, "date": date, "results": clean}


@app.get("/api/health")
def health():
    return jsonify(ok=True)


@app.post("/api/races")
def create_race():
    if not request.is_json:
        return jsonify(error="يجب إرسال JSON"), 415
    try:
        race = validate_race(request.get_json(silent=True))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    db = get_db()
    cur = db.execute(
        "INSERT OR IGNORE INTO races (id, class_name, distance, race_date, received_at, payload) VALUES (?,?,?,?,?,?)",
        (race["id"], race["className"], race["distance"], race["date"],
         datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(race, ensure_ascii=False)),
    )
    db.commit()
    if cur.rowcount == 0:
        return jsonify(id=race["id"], status="duplicate"), 200
    return jsonify(id=race["id"], status="created"), 201


@app.get("/api/races")
def list_races():
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
    except ValueError:
        return jsonify(error="limit غير صالح"), 400
    params, where = [], ""
    if request.args.get("class"):
        where = "WHERE class_name = ?"
        params.append(request.args["class"][:120])
    rows = get_db().execute(
        f"SELECT payload FROM races {where} ORDER BY race_date DESC LIMIT ?", (*params, limit)
    ).fetchall()
    return jsonify(races=[json.loads(r["payload"]) for r in rows])


init_db()
