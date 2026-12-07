import unittest

from yarda import db
from yarda.importer import parse_class_blocks, _excel_date


def _sample_cells():
    """ترتيب مطابق لملف الرقمنة: عنوان القسم ثم صف العناوين ثم التلاميذ (قائمتان جنباً إلى جنب)."""
    cells = {}
    # الأعمدة: A=1 معيد، D=4 الجنس، E=5 تاريخ الميلاد، H=8 اللقب، O=15 الرقم
    #          S=19 معيد، T=20 الجنس، U=21 تاريخ الميلاد، Z=26 اللقب، AB=28 الرقم
    cells[(4, 7)] = "قوائم تلاميذ قسم  1 متوسط1"
    for col, text in [(1, "معيد"), (4, "الجنس"), (5, "تاريخ الميلاد"), (8, "اللقب و الاسم"),
                      (15, "الرقم"), (19, "معيد"), (20, "الجنس"), (21, "تاريخ الميلاد"),
                      (26, "اللقب و الاسم"), (28, "الرقم")]:
        cells[(7, col)] = text
    cells[(8, 4)] = "أنثى"
    cells[(8, 5)] = 42305.0
    cells[(8, 8)] = "مرابط بتول"
    cells[(8, 15)] = 33.0
    cells[(8, 19)] = "لا"
    cells[(8, 20)] = "أنثى"
    cells[(8, 21)] = 42133.0
    cells[(8, 26)] = "أغروس يمينة"
    cells[(8, 28)] = 1.0
    cells[(9, 19)] = "نعم"
    cells[(9, 20)] = "ذكر"
    cells[(9, 26)] = "أمحمد أيوب"
    cells[(9, 28)] = 2.0
    cells[(10, 1)] = "المجموع"
    # قسم ثانٍ بعد ذلك
    cells[(60, 7)] = "قوائم تلاميذ قسم  3 متوسط1"
    for col, text in [(20, "الجنس"), (21, "تاريخ الميلاد"), (26, "اللقب و الاسم"), (28, "الرقم")]:
        cells[(61, col)] = text
    cells[(62, 20)] = "ذكر"
    cells[(62, 26)] = "بالحاجي بلقاسم"
    return cells


class ParseTests(unittest.TestCase):
    def test_blocks_and_columns(self):
        blocks = parse_class_blocks(_sample_cells())
        self.assertEqual([b.name for b in blocks], ["1 متوسط1", "3 متوسط1"])

        first = blocks[0].students
        self.assertEqual(len(first), 3)  # مرابط + أغروس + أمحمد
        names = {s.full_name for s in first}
        self.assertIn("أغروس يمينة", names)
        ammohamed = next(s for s in first if s.full_name == "أمحمد أيوب")
        self.assertTrue(ammohamed.is_repeater)
        self.assertEqual(ammohamed.gender, "ذكر")
        self.assertEqual(ammohamed.number, 2)

        self.assertEqual(len(blocks[1].students), 1)

    def test_excel_serial_dates(self):
        self.assertEqual(_excel_date(42305.0), "2015-10-28")
        self.assertIsNone(_excel_date(None))


class DbTests(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def test_students_by_class_and_teacher(self):
        db.add_student(self.conn, "تلميذ أ", "1 متوسط1", gender="ذكر", number=1)
        db.add_student(self.conn, "تلميذة ب", "1 متوسط1", gender="أنثى", number=2)
        db.add_student(self.conn, "تلميذ ج", "3 متوسط1", gender="ذكر")
        db.assign_teacher(self.conn, "1 متوسط1", "خليفي أيمن")

        self.assertEqual(len(db.students_in_class(self.conn, "1 متوسط1")), 2)
        mine = db.students_of_teacher(self.conn, "خليفي أيمن")
        self.assertEqual([r["full_name"] for r in mine], ["تلميذ أ", "تلميذة ب"])
        self.assertEqual(len(db.classes_of_teacher(self.conn, "خليفي أيمن")), 1)

    def test_no_duplicate_students_without_birth_date(self):
        db.add_student(self.conn, "بوعلام طه", "1 متوسط1")
        db.add_student(self.conn, "بوعلام طه", "1 متوسط1")
        count = self.conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        self.assertEqual(count, 1)

    def test_absence_recording(self):
        sid = db.add_student(self.conn, "تلميذ تجريبي", "1 متوسط1", gender="ذكر")
        db.record_absence(self.conn, sid, "2026-12-03", "غياب غير مبرر", slots=[1, 2])
        self.assertEqual(db.absent_students_on(self.conn, "2026-12-03"), {sid})
        with self.assertRaises(ValueError):
            db.record_absence(self.conn, sid, "2026-12-03", "نوع غير موجود")


class ViewTests(unittest.TestCase):
    def test_daily_summary_counts_absent_per_class(self):
        conn = db.connect(":memory:")
        a = db.add_student(conn, "تلميذ أ", "1 متوسط1", gender="ذكر")
        db.add_student(conn, "تلميذ ب", "1 متوسط1", gender="أنثى")
        db.add_student(conn, "تلميذ ج", "3 متوسط1", gender="ذكر")
        db.record_absence(conn, a, "2026-12-07", "غياب غير مبرر")
        rows = {r["class_name"]: r for r in db.daily_class_summary(conn, "2026-12-07")}
        self.assertEqual((rows["1 متوسط1"]["total"], rows["1 متوسط1"]["absent"]), (2, 1))
        self.assertEqual((rows["3 متوسط1"]["total"], rows["3 متوسط1"]["absent"]), (1, 0))

    def test_list_classes_shows_teacher(self):
        conn = db.connect(":memory:")
        db.add_student(conn, "تلميذ أ", "1 متوسط1")
        db.assign_teacher(conn, "1 متوسط1", "خليفي أيمن")
        row = db.list_classes(conn)[0]
        self.assertEqual(row["teacher"], "خليفي أيمن")
        self.assertEqual(row["total"], 1)


if __name__ == "__main__":
    unittest.main()
