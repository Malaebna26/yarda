"""ChronoSprint sync server: يستقبل نتائج السباقات من الأساتذة ويحفظها في SQLite.

التشغيل:
    export SYNC_API_KEY="مفتاح-طويل-عشوائي"
    export SYNC_DB="/var/lib/chronosprint/data.db"   # اختياري
    flask --app server.app run --port 8000
"""
import hmac
import json
import os
import sqlite3
from datetime import datetime, timezone

from flask import Flask, jsonify, request, g

MAX_BODY = 256 * 1024
MAX_RESULTS = 200

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY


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


def _api_key_ok():
    expected = os.environ.get("SYNC_API_KEY", "")
    given = request.headers.get("X-Api-Key", "")
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


def _allowed_origins():
    raw = os.environ.get(
        "SYNC_CORS_ORIGINS",
        "https://localhost,http://localhost,capacitor://localhost",
    )
    return {o.strip() for o in raw.split(",") if o.strip()}


@app.after_request
def add_cors(resp):
    origin = request.headers.get("Origin", "")
    if origin and origin in _allowed_origins():
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Vary"] = "Origin"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Api-Key"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.before_request
def require_key():
    if request.method == "OPTIONS":          # طلب preflight من المتصفح: لا يحمل المفتاح
        return ("", 204)
    if request.path == "/api/health":
        return None
    if not _api_key_ok():
        return jsonify(error="unauthorized"), 401
    return None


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
        params.append(request.args["class"])
    rows = get_db().execute(
        f"SELECT payload FROM races {where} ORDER BY race_date DESC LIMIT ?", (*params, limit)
    ).fetchall()
    return jsonify(races=[json.loads(r["payload"]) for r in rows])


# إنشاء الجدول عند بدء التشغيل
init_db()
