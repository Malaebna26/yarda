import unittest

from yarda.calc import absence_hours_for_slots, daily_summary, monthly_rate, percent


class CalcTests(unittest.TestCase):
    def test_daily_percent_matches_official_example(self):
        # المثال الرسمي في الفيديو: 31 غائباً من 513 = 6.04%
        s = daily_summary(513, 31)
        self.assertEqual(s.absence_percent, 6.04)
        self.assertEqual(s.present_students, 482)

    def test_monthly_matches_video_example(self):
        # المثال في الفيديو: 126 ساعة × 27 تلميذاً = 3402، غيابات 48 ساعة، نسبة الغياب 1.41%
        r = monthly_rate(class_hours=126, students=27, absence_hours=48)
        self.assertEqual(r.total_hours, 3402)
        self.assertEqual(r.presence_hours, 3354)
        self.assertEqual(r.attendance_percent, 98.59)
        self.assertEqual(r.absence_percent, 1.41)

    def test_full_day_absence_counts_all_slots(self):
        self.assertEqual(absence_hours_for_slots(None), 8)
        self.assertEqual(absence_hours_for_slots([1, 2, 9, 0]), 2)

    def test_zero_division_is_safe(self):
        self.assertEqual(percent(5, 0), 0.0)
        self.assertEqual(daily_summary(0, 0).absence_percent, 0.0)

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            daily_summary(10, 11)
        with self.assertRaises(ValueError):
            monthly_rate(10, 10, 101)


if __name__ == "__main__":
    unittest.main()
