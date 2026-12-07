"""حسابات ياردة: نسب الغياب والحضور. دوال نقية بدون قاعدة بيانات أو واجهة."""

from dataclasses import dataclass

PERIOD_SLOTS = 8  # عدد الحصص في اليوم الدراسي


def percent(part: float, whole: float) -> float:
    """نسبة مئوية مقربة إلى منزلتين، وتعيد 0 إذا كان المقام صفراً."""
    if not whole:
        return 0.0
    return round(part * 100 / whole, 2)


def absence_hours_for_slots(slots: list[int] | None) -> int:
    """عدد ساعات الغياب. None تعني اليوم كاملاً (جميع الحصص)."""
    if slots is None:
        return PERIOD_SLOTS
    valid = {s for s in slots if 1 <= s <= PERIOD_SLOTS}
    return len(valid)


@dataclass(frozen=True)
class DailySummary:
    total_students: int
    absent_students: int

    @property
    def present_students(self) -> int:
        return self.total_students - self.absent_students

    @property
    def absence_percent(self) -> float:
        return percent(self.absent_students, self.total_students)


def daily_summary(total_students: int, absent_students: int) -> DailySummary:
    if absent_students > total_students:
        raise ValueError("عدد الغائبين أكبر من عدد التلاميذ")
    return DailySummary(total_students, absent_students)


@dataclass(frozen=True)
class MonthlyRate:
    total_hours: int       # الحضور الكلي = ساعات الشهر × عدد التلاميذ
    absence_hours: int     # الغيابات بالساعة
    presence_hours: int    # الحضور الفعلي = الكلي − الغيابات
    attendance_percent: float
    absence_percent: float


def monthly_rate(class_hours: int, students: int, absence_hours: int) -> MonthlyRate:
    """
    class_hours: ساعات الدراسة في الشهر للقسم (مثلاً 126)
    students: عدد تلاميذ القسم
    absence_hours: مجموع ساعات غياب التلاميذ في الشهر
    """
    if absence_hours < 0 or class_hours < 0 or students < 0:
        raise ValueError("القيم يجب أن تكون موجبة")
    total = class_hours * students
    if absence_hours > total:
        raise ValueError("ساعات الغياب أكبر من الحضور الكلي")
    presence = total - absence_hours
    att = percent(presence, total)
    return MonthlyRate(
        total_hours=total,
        absence_hours=absence_hours,
        presence_hours=presence,
        attendance_percent=att,
        absence_percent=round(100 - att, 2) if total else 0.0,
    )
