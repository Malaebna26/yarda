"""قاعدة البيانات المحلية (SQLite). كل شيء يبقى على جهاز المستخدم."""

import json
import sqlite3
from datetime import date

GENDERS = ("ذكر", "أنثى")
ABSENCE_KINDS = (
    "عطلة مرضية",
    "عطلة استثنائية",
    "تكوين أو مهمة",
    "عطلة أمومة",
    "غياب مبرر",
    "غياب غير مبرر",
    "أخرى",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS teachers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name   TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS classes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,            -- مثال: 1 متوسط1
    teacher_id  INTEGER REFERENCES teachers(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS students (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id     INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    number       INTEGER,                       -- الرقم في القائمة
    full_name    TEXT NOT NULL,
    birth_date   TEXT,                          -- YYYY-MM-DD
    gender       TEXT CHECK (gender IN ('ذكر', 'أنثى')),
    is_repeater  INTEGER NOT NULL DEFAULT 0     -- معيد
);
CREATE TABLE IF NOT EXISTS absences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    day         TEXT NOT NULL,                  -- YYYY-MM-DD
    kind        TEXT NOT NULL,
    slots       TEXT,                           -- JSON: [1,2,3] أو null لليوم كاملاً
    note        TEXT
);
CREATE INDEX IF NOT EXISTS idx_absences_day ON absences(day);
CREATE INDEX IF NOT EXISTS idx_students_class ON students(class_id);
"""


def connect(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _clean(text: str) -> str:
    return " ".join((text or "").split())


# ---------- الأساتذة والأقسام ----------

def get_or_create_teacher(conn, full_name: str) -> int:
    name = _clean(full_name)
    if not name:
        raise ValueError("اسم الأستاذ مطلوب")
    conn.execute("INSERT OR IGNORE INTO teachers (full_name) VALUES (?)", (name,))
    conn.commit()
    return conn.execute("SELECT id FROM teachers WHERE full_name=?", (name,)).fetchone()["id"]


def get_or_create_class(conn, name: str) -> int:
    clean = _clean(name)
    if not clean:
        raise ValueError("اسم القسم مطلوب")
    conn.execute("INSERT OR IGNORE INTO classes (name) VALUES (?)", (clean,))
    conn.commit()
    return conn.execute("SELECT id FROM classes WHERE name=?", (clean,)).fetchone()["id"]


def assign_teacher(conn, class_name: str, teacher_name: str | None) -> None:
    """يربط القسم بأستاذه. إذا كان teacher_name فارغاً يُلغى الربط."""
    class_id = get_or_create_class(conn, class_name)
    teacher_id = get_or_create_teacher(conn, teacher_name) if teacher_name else None
    conn.execute("UPDATE classes SET teacher_id=? WHERE id=?", (teacher_id, class_id))
    conn.commit()


def classes_of_teacher(conn, teacher_name: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT c.* FROM classes c JOIN teachers t ON t.id = c.teacher_id "
        "WHERE t.full_name=? ORDER BY c.name",
        (_clean(teacher_name),),
    ).fetchall()


# ---------- التلاميذ ----------

def add_student(conn, full_name: str, class_name: str, gender: str | None = None,
                birth_date: str | None = None, number: int | None = None,
                is_repeater: bool = False) -> int:
    name = _clean(full_name)
    if not name:
        raise ValueError("الاسم مطلوب")
    if gender is not None and gender not in GENDERS:
        raise ValueError("الجنس يجب أن يكون ذكر أو أنثى")
    if birth_date is not None:
        date.fromisoformat(birth_date)  # يرفع خطأ إذا كان التاريخ غير صالح
    class_id = get_or_create_class(conn, class_name)

    # مقارنة تتعامل مع القيم الفارغة (IS) لأن UNIQUE في SQLite لا يمنع تكرار NULL
    existing = conn.execute(
        "SELECT id FROM students WHERE class_id=? AND full_name=? AND birth_date IS ?",
        (class_id, name, birth_date),
    ).fetchone()
    if existing:
        return existing["id"]

    cur = conn.execute(
        "INSERT INTO students (class_id, number, full_name, birth_date, gender, is_repeater) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (class_id, number, name, birth_date, gender, 1 if is_repeater else 0),
    )
    conn.commit()
    return cur.lastrowid


def students_in_class(conn, class_name: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT s.* FROM students s JOIN classes c ON c.id = s.class_id "
        "WHERE c.name=? ORDER BY s.number, s.full_name",
        (_clean(class_name),),
    ).fetchall()


def students_of_teacher(conn, teacher_name: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT s.*, c.name AS class_name FROM students s "
        "JOIN classes c ON c.id = s.class_id JOIN teachers t ON t.id = c.teacher_id "
        "WHERE t.full_name=? ORDER BY c.name, s.number",
        (_clean(teacher_name),),
    ).fetchall()


# ---------- الغيابات ----------

def record_absence(conn, student_id: int, day: str, kind: str,
                   slots: list[int] | None = None, note: str | None = None) -> int:
    if kind not in ABSENCE_KINDS:
        raise ValueError("نوع الغياب غير معروف")
    date.fromisoformat(day)
    cur = conn.execute(
        "INSERT INTO absences (student_id, day, kind, slots, note) VALUES (?, ?, ?, ?, ?)",
        (student_id, day, kind, json.dumps(slots) if slots is not None else None, note),
    )
    conn.commit()
    return cur.lastrowid


def absent_students_on(conn, day: str) -> set[int]:
    rows = conn.execute("SELECT DISTINCT student_id FROM absences WHERE day=?", (day,)).fetchall()
    return {r["student_id"] for r in rows}


def absences_between(conn, start: str, end: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT a.*, c.name AS class_name FROM absences a "
        "JOIN students s ON s.id = a.student_id JOIN classes c ON c.id = s.class_id "
        "WHERE a.day BETWEEN ? AND ? ORDER BY a.day",
        (start, end),
    ).fetchall()


# ---------- عرض الواجهة ----------

def list_classes(conn) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT c.id, c.name, t.full_name AS teacher, "
        "(SELECT COUNT(*) FROM students s WHERE s.class_id = c.id) AS total "
        "FROM classes c LEFT JOIN teachers t ON t.id = c.teacher_id ORDER BY c.name"
    ).fetchall()


def list_teachers(conn) -> list[str]:
    return [r["full_name"] for r in conn.execute("SELECT full_name FROM teachers ORDER BY full_name")]


def daily_class_summary(conn, day: str) -> list[dict]:
    """لكل قسم: عدد التلاميذ وعدد الغائبين في يوم معين (الغائب = له سجل غياب في ذلك اليوم)."""
    rows = conn.execute(
        "SELECT c.name AS class_name, "
        "(SELECT COUNT(*) FROM students s WHERE s.class_id = c.id) AS total, "
        "(SELECT COUNT(DISTINCT a.student_id) FROM absences a "
        " JOIN students s ON s.id = a.student_id "
        " WHERE s.class_id = c.id AND a.day = ?) AS absent "
        "FROM classes c ORDER BY c.name",
        (day,),
    ).fetchall()
    return [dict(r) for r in rows]
