"""واجهة ياردة (PySide6). الواجهة عربية من اليمين إلى اليسار."""

import os
import sys

from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDateEdit, QFileDialog, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import db
from .calc import percent
from .importer import import_xlsx


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "Yarda")
    os.makedirs(path, exist_ok=True)
    return path


def open_database():
    return db.connect(os.path.join(data_dir(), "yarda.db"))


def _item(text) -> QTableWidgetItem:
    it = QTableWidgetItem(str(text))
    it.setTextAlignment(Qt.AlignCenter)
    return it


class ClassesTab(QWidget):
    """التلاميذ: استيراد الملف، وربط كل قسم بأستاذه، وعرض تلاميذ القسم."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn

        self.import_btn = QPushButton("استيراد من ملف الرقمنة (Excel)")
        self.import_btn.clicked.connect(self.import_file)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["القسم", "الأستاذ", "عدد التلاميذ", "تغيير الأستاذ"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellClicked.connect(self.on_cell_clicked)

        self.students = QTableWidget(0, 5)
        self.students.setHorizontalHeaderLabels(["الرقم", "اللقب والاسم", "الجنس", "تاريخ الميلاد", "معيد"])
        self.students.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.students.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.class_names: list[str] = []
        layout = QVBoxLayout(self)
        layout.addWidget(self.import_btn)
        layout.addWidget(QLabel("الأقسام:"))
        layout.addWidget(self.table)
        layout.addWidget(QLabel("تلاميذ القسم المختار:"))
        layout.addWidget(self.students)
        self.refresh()

    def refresh(self):
        rows = db.list_classes(self.conn)
        self.class_names = [r["name"] for r in rows]
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.table.setItem(i, 0, _item(r["name"]))
            self.table.setItem(i, 1, _item(r["teacher"] or "— غير معيّن —"))
            self.table.setItem(i, 2, _item(r["total"]))
            self.table.setItem(i, 3, _item("تغيير"))

    def on_cell_clicked(self, row, col):
        if row >= len(self.class_names):
            return
        class_name = self.class_names[row]
        self._show_students(class_name)
        if col == 3:
            self._choose_teacher(class_name)

    def _show_students(self, class_name):
        rows = db.students_in_class(self.conn, class_name)
        self.students.setRowCount(len(rows))
        for i, s in enumerate(rows):
            self.students.setItem(i, 0, _item(s["number"] or ""))
            self.students.setItem(i, 1, _item(s["full_name"]))
            self.students.setItem(i, 2, _item(s["gender"] or ""))
            self.students.setItem(i, 3, _item(s["birth_date"] or ""))
            self.students.setItem(i, 4, _item("نعم" if s["is_repeater"] else ""))

    def _choose_teacher(self, class_name):
        teachers = db.list_teachers(self.conn)
        name, ok = QInputDialog.getItem(
            self, "تعيين أستاذ", f"أستاذ قسم {class_name}:",
            ["— بدون أستاذ —"] + teachers + ["أستاذ جديد..."], 0, False,
        )
        if not ok:
            return
        if name == "أستاذ جديد...":
            new, ok2 = QInputDialog.getText(self, "أستاذ جديد", "اللقب والاسم:")
            if not ok2 or not new.strip():
                return
            name = new.strip()
        db.assign_teacher(self.conn, class_name, None if name == "— بدون أستاذ —" else name)
        self.refresh()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر ملف الرقمنة", "", "Excel (*.xlsx)")
        if not path:
            return
        try:
            report = import_xlsx(self.conn, path)
        except Exception as e:  # نعرض الخطأ للمستخدم بدل إغلاق البرنامج
            QMessageBox.critical(self, "خطأ في الاستيراد", str(e))
            return
        self.refresh()
        QMessageBox.information(
            self, "تم الاستيراد",
            f"عدد الأقسام: {report.classes}\nتلاميذ جدد: {report.added}\nمكرر تم تجاهله: {report.already_present}",
        )


class AbsenceTab(QWidget):
    """الغيابات: اختيار قسم ويوم، ثم تسجيل غياب تلاميذ محددين."""

    KINDS = db.ABSENCE_KINDS

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.class_combo = QComboBox()
        self.class_combo.currentIndexChanged.connect(self.load_students)
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.dateChanged.connect(self.load_students)
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(self.KINDS)
        self.students = QListWidget()
        self.students.setSelectionMode(QAbstractItemView.ExtendedSelection)
        save = QPushButton("تسجيل الغياب للتلاميذ المختارين (اليوم كاملاً)")
        save.clicked.connect(self.save)

        top = QHBoxLayout()
        top.addWidget(QLabel("القسم:"))
        top.addWidget(self.class_combo)
        top.addWidget(QLabel("التاريخ:"))
        top.addWidget(self.date_edit)
        top.addWidget(QLabel("نوع الغياب:"))
        top.addWidget(self.kind_combo)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.students)
        layout.addWidget(save)
        self.reload_classes()

    def reload_classes(self):
        current = self.class_combo.currentText()
        self.class_combo.blockSignals(True)
        self.class_combo.clear()
        self.class_combo.addItems([r["name"] for r in db.list_classes(self.conn)])
        idx = self.class_combo.findText(current)
        if idx >= 0:
            self.class_combo.setCurrentIndex(idx)
        self.class_combo.blockSignals(False)
        self.load_students()

    def load_students(self):
        self.students.clear()
        class_name = self.class_combo.currentText()
        if not class_name:
            return
        absent = db.absent_students_on(self.conn, self.date_edit.date().toString("yyyy-MM-dd"))
        for s in db.students_in_class(self.conn, class_name):
            item = QListWidgetItem(s["full_name"])
            item.setData(Qt.UserRole, s["id"])
            if s["id"] in absent:
                item.setForeground(QBrush(Qt.red))
                item.setText(s["full_name"] + "  (مسجّل غائباً)")
            self.students.addItem(item)

    def save(self):
        day = self.date_edit.date().toString("yyyy-MM-dd")
        selected = self.students.selectedItems()
        if not selected:
            QMessageBox.information(self, "تنبيه", "اختر تلميذاً واحداً على الأقل.")
            return
        for item in selected:
            db.record_absence(self.conn, item.data(Qt.UserRole), day, self.kind_combo.currentText())
        self.load_students()


class DailyTab(QWidget):
    """التقرير اليومي: عدد التلاميذ والغائبين ونسبة الغياب لكل قسم في يوم محدد."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.dateChanged.connect(self.refresh)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["القسم", "عدد التلاميذ", "الغائبون", "الحاضرون", "نسبة الغياب %"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        top = QHBoxLayout()
        top.addWidget(QLabel("اليوم:"))
        top.addWidget(self.date_edit)
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        rows = db.daily_class_summary(self.conn, self.date_edit.date().toString("yyyy-MM-dd"))
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            total, absent = r["total"], r["absent"]
            self.table.setItem(i, 0, _item(r["class_name"]))
            self.table.setItem(i, 1, _item(total))
            self.table.setItem(i, 2, _item(absent))
            self.table.setItem(i, 3, _item(total - absent))
            self.table.setItem(i, 4, _item(f"{percent(absent, total):.2f}"))


class MainWindow(QMainWindow):
    def __init__(self, conn):
        super().__init__()
        self.setWindowTitle("ياردة - مكتب مستشار التربية")
        self.resize(1000, 650)
        self.classes_tab = ClassesTab(conn)
        self.absence_tab = AbsenceTab(conn)
        self.daily_tab = DailyTab(conn)

        tabs = QTabWidget()
        tabs.addTab(self.classes_tab, "التلاميذ والأقسام")
        tabs.addTab(self.absence_tab, "الغيابات")
        tabs.addTab(self.daily_tab, "التقرير اليومي")
        tabs.currentChanged.connect(self._on_tab_changed)
        self.setCentralWidget(tabs)
        self._tabs = tabs

    def _on_tab_changed(self, index):
        widget = self._tabs.widget(index)
        if widget is self.absence_tab:
            self.absence_tab.reload_classes()
        elif widget is self.daily_tab:
            self.daily_tab.refresh()
        elif widget is self.classes_tab:
            self.classes_tab.refresh()


def main() -> int:
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    window = MainWindow(open_database())
    window.show()
    return app.exec()
