"""الاستيراد من ملف الرقمنة (xlsx) الذي تصدره الرقمنة الرسمية.

الملف يحتوي على كتل متتالية، كل كتلة لقسم، تبدأ بعنوان «قوائم تلاميذ قسم <اسم القسم>».
داخل الكتلة صف عناوين فيه: اللقب و الاسم، الجنس، تاريخ الميلاد، الرقم، معيد.
قد تكون هناك قائمتان جنباً إلى جنب في الكتلة نفسها، لذلك يُقرأ كل عمود أسماء على حدة.

ملاحظة: مكتبة openpyxl ترفض بعض هذه الملفات بسبب تنسيقها، لذلك نقرأ XML مباشرة بمكتبات Python القياسية.
"""

import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .db import add_student

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TITLE_PREFIX = "قوائم تلاميذ قسم"
NAME_HEADERS = ("اللقب و الاسم", "اللقب والاسم", "اللقب و الإسم", "اللقب والإسم")
EXCEL_EPOCH = datetime(1899, 12, 30)
GENDER_MAP = {"ذكر": "ذكر", "أنثى": "أنثى", "انثى": "أنثى"}


@dataclass
class StudentRow:
    full_name: str
    gender: str | None
    birth_date: str | None
    number: int | None
    is_repeater: bool


@dataclass
class ClassBlock:
    name: str
    students: list[StudentRow] = field(default_factory=list)


@dataclass
class ImportReport:
    classes: int = 0
    added: int = 0
    already_present: int = 0
    class_names: list[str] = field(default_factory=list)


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def read_first_sheet(path: str) -> dict[tuple[int, int], object]:
    """يعيد {(صف, عمود): القيمة} للورقة الأولى. القيم نصوص أو أرقام."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{NS}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{NS}t")))

        sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheets:
            raise ValueError("الملف لا يحتوي على أوراق عمل")
        sheet = ET.fromstring(z.read(sheets[0]))

    cells: dict[tuple[int, int], object] = {}
    for c in sheet.iter(f"{NS}c"):
        ref = c.get("r") or ""
        m = re.match(r"([A-Z]+)(\d+)$", ref)
        if not m:
            continue
        key = (int(m.group(2)), _col_index(m.group(1)))
        kind = c.get("t")
        v = c.find(f"{NS}v")
        if kind == "s" and v is not None:
            value = shared[int(v.text)]
        elif kind == "inlineStr":
            value = "".join(t.text or "" for t in c.iter(f"{NS}t"))
        elif v is not None and v.text is not None:
            try:
                value = float(v.text)
            except ValueError:
                value = v.text
        else:
            continue
        cells[key] = value
    return cells


def _excel_date(value) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, float):
        return (EXCEL_EPOCH + timedelta(days=int(value))).date().isoformat()
    text = _clean(value)
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


SUMMARY_LABELS = {"جدد", "معيدين", "الذكور", "الإناث", "الاناث", "مجموع", "المجموع"}


def _looks_like_name(text: str) -> bool:
    """يستبعد الخانات الفارغة وخانات الإحصاء (أرقام أو عناوين مثل جدد ومجموع)."""
    if not text or text in SUMMARY_LABELS:
        return False
    if text.replace(" ", "").isdigit():
        return False
    return any("\u0600" <= ch <= "\u06FF" or ch.isalpha() for ch in text)


def _to_int(value) -> int | None:
    """الرقم قد يُخزَّن كرقم أو كنص (مثل '1')."""
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _text(cells, row, col) -> str:
    v = cells.get((row, col))
    return _clean(v) if isinstance(v, str) else ""


def parse_class_blocks(cells: dict[tuple[int, int], object]) -> list[ClassBlock]:
    max_row = max((r for r, _ in cells), default=0)

    titles = []
    for (r, c), v in sorted(cells.items()):
        if isinstance(v, str) and _clean(v).startswith(TITLE_PREFIX):
            titles.append((r, _clean(v)[len(TITLE_PREFIX):].strip()))

    blocks: list[ClassBlock] = []
    for i, (start, name) in enumerate(titles):
        end = titles[i + 1][0] if i + 1 < len(titles) else max_row + 1
        block = ClassBlock(name=name)

        # صف العناوين: أول صف بعد العنوان فيه خانة «اللقب و الاسم»
        header_row = None
        for r in range(start + 1, end):
            if any(_text(cells, r, c).startswith("اللقب") for c in range(1, 40)):
                header_row = r
                break
        if header_row is None:
            blocks.append(block)
            continue

        headers = {c: _text(cells, header_row, c) for (r, c) in cells if r == header_row}
        name_cols = [c for c, h in headers.items() if h in NAME_HEADERS]

        for name_col in name_cols:
            gender_col = _nearest(headers, name_col, "الجنس", before=True)
            date_col = _nearest(headers, name_col, "تاريخ الميلاد", before=True)
            repeat_col = _nearest(headers, name_col, "معيد", before=True)
            number_col = _nearest(headers, name_col, "الرقم", before=False)

            for r in range(header_row + 1, end):
                full_name = _text(cells, r, name_col)
                if not _looks_like_name(full_name):
                    continue
                gender_raw = _text(cells, r, gender_col) if gender_col else ""
                number = cells.get((r, number_col)) if number_col else None
                repeat_raw = _text(cells, r, repeat_col) if repeat_col else ""
                block.students.append(StudentRow(
                    full_name=full_name,
                    gender=GENDER_MAP.get(gender_raw),
                    birth_date=_excel_date(cells.get((r, date_col))) if date_col else None,
                    number=_to_int(number),
                    is_repeater=repeat_raw == "نعم",
                ))
        blocks.append(block)
    return blocks


def _nearest(headers: dict[int, str], anchor: int, label: str, before: bool) -> int | None:
    """أقرب عمود يحمل العنوان label، قبل العمود المرجعي أو بعده، ضمن مسافة 8 أعمدة."""
    candidates = []
    for c, h in headers.items():
        if h != label:
            continue
        dist = anchor - c if before else c - anchor
        if 0 < dist <= 8:
            candidates.append((dist, c))
    return min(candidates)[1] if candidates else None


def import_xlsx(conn, path: str) -> ImportReport:
    blocks = parse_class_blocks(read_first_sheet(path))
    report = ImportReport()
    for block in blocks:
        if not block.students:
            continue
        report.classes += 1
        report.class_names.append(block.name)
        for s in block.students:
            before = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
            add_student(conn, s.full_name, block.name, gender=s.gender,
                        birth_date=s.birth_date, number=s.number, is_repeater=s.is_repeater)
            after = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
            if after > before:
                report.added += 1
            else:
                report.already_present += 1
    return report
