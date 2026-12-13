"""Fayllarni o'qish: CSV/TSV/XLSX/XLS, tozalash qoidalari, tur aniqlash va qiymatlarni o'girish.

Tozalash (TZ): ustun nomlari snake_case, takrorlanganiga _2, bo'shiga column_N; bo'sh qatorlar tashlanadi;
birlashtirilgan kataklar yuqori-chap qiymat bilan to'ldiriladi; formulalar o'rniga hisoblangan qiymatlar;
"1 250 000,50" kabi sonlar; Excel seriya sanalari (45291).
"""

import csv
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from app.files.models import FileType

FILE_EXTENSIONS = {".csv": FileType.CSV, ".tsv": FileType.TSV, ".xlsx": FileType.XLSX, ".xls": FileType.XLS}
# Bundan katta XLSX "read_only" rejimda o'qiladi: xotira tejaladi, lekin birlashtirilgan kataklar to'ldirilmaydi
XLSX_FULL_LOAD_MAX_BYTES = 25 * 1024 * 1024
DETECT_SAMPLE_ROWS = 1000
PREVIEW_ROWS = 100
DETECT_THRESHOLD = 0.95
CSV_DELIMITERS = [",", ";", "\t", "|"]

_XLS_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class FileParseError(Exception):
    pass


class ColumnType(StrEnum):
    NUMBER = "number"
    TEXT = "text"
    DATE = "date"
    DATETIME = "datetime"
    BOOLEAN = "boolean"


DATE_FORMATS = {"DD.MM.YYYY": "%d.%m.%Y", "YYYY-MM-DD": "%Y-%m-%d", "MM/DD/YYYY": "%m/%d/%Y"}
_TIME_SUFFIXES = ("", " %H:%M", " %H:%M:%S", "T%H:%M", "T%H:%M:%S")
_TRUE = {"true", "yes", "y", "ha", "да", "t", "rost"}
_FALSE = {"false", "no", "n", "yo'q", "yoq", "нет", "f", "yolg'on"}
_SPACED_RE = re.compile(r"[+-]?\d{1,3}( \d{3})+([.,]\d+)?")
_NUMBER_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_EXCEL_EPOCH = datetime(1899, 12, 30)


@dataclass
class ReadOptions:
    sheet: str | None = None
    # Sarlavha qatorining raqami (1 dan). 0: sarlavha yo'q, nomlar column_N bo'ladi.
    header_row: int = 1
    # Sarlavhadan keyin o'tkazib yuboriladigan qatorlar soni
    skip_rows: int = 0
    delimiter: str | None = None
    encoding: str | None = None


@dataclass
class ColumnInfo:
    index: int
    source_name: str
    name: str
    type: ColumnType
    date_format: str | None = None


@dataclass
class InspectResult:
    sheets: list[str] | None
    sheet: str | None
    encoding: str | None
    delimiter: str | None
    columns: list[ColumnInfo]
    rows: list[list[Any]] = field(default_factory=list)


# ---------------------------------------------------------------- Fayl turi va imzo


def detect_file_type(filename: str) -> FileType | None:
    return FILE_EXTENSIONS.get(Path(filename).suffix.lower())


def check_signature(path: Path, file_type: FileType) -> None:
    """Kengaytma fayl mazmuniga mosligini tekshiradi (nomi o'zgartirilgan fayllarga qarshi)."""
    with path.open("rb") as f:
        head = f.read(65536)
    if file_type == FileType.XLSX:
        if not zipfile.is_zipfile(path):
            raise FileParseError("Fayl XLSX formatida emas")
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
        if "xl/workbook.xml" not in names:
            raise FileParseError("Fayl XLSX formatida emas")
        if any(n.lower().endswith("vbaproject.bin") for n in names):
            raise FileParseError("Makrosli Excel fayllari (.xlsm) qabul qilinmaydi")
    elif file_type == FileType.XLS:
        if not head.startswith(_XLS_SIGNATURE):
            raise FileParseError("Fayl XLS formatida emas")
    elif b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FileParseError("Fayl matnli CSV emas")


# ---------------------------------------------------------------- CSV: kodirovka va ajratgich


def detect_encoding(path: Path) -> str:
    with path.open("rb") as f:
        sample = f.read(1024 * 1024)
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError as exc:
        # Namuna oxirida harf yarmida kesilgan bo'lishi mumkin
        if exc.start >= len(sample) - 4:
            return "utf-8"
    if _looks_like_cp1251(sample):
        return "cp1251"
    from charset_normalizer import from_bytes

    best = from_bytes(sample, cp_isolation=["cp1251", "cp1252", "koi8_r", "utf_16", "latin_1"]).best()
    return best.encoding if best else "cp1251"


def _looks_like_cp1251(sample: bytes) -> bool:
    """Kirill matni (o'zbek/rus): yuqori baytlar cp1251'da kirill harflari va so'z ichida ketma-ket keladi.

    Qisqa fayllarda umumiy aniqlagich (charset-normalizer) ko'pincha cp1252 deb adashadi.
    Lotin urg'uli harflari (café) esa yakka-yakka keladi, shuning uchun ketma-ketlik ham tekshiriladi.
    """
    high = [i for i, b in enumerate(sample) if b >= 0x80]
    if not high:
        return False
    text = sample.decode("cp1251", errors="replace")
    letters = [ch for ch in text if ord(ch) >= 0x80]
    cyrillic = sum(1 for ch in letters if "\u0400" <= ch <= "\u04ff")
    high_set = set(high)
    paired = sum(1 for i in high if i - 1 in high_set or i + 1 in high_set)
    return cyrillic / len(letters) >= 0.8 and paired / len(high) >= 0.5


def detect_delimiter(path: Path, encoding: str, file_type: FileType) -> str:
    if file_type == FileType.TSV:
        return "\t"
    with path.open(encoding=encoding, errors="replace", newline="") as f:
        sample = f.read(64 * 1024)
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(CSV_DELIMITERS)).delimiter
    except csv.Error:
        lines = [line for line in sample.splitlines()[:20] if line.strip()]
        counts = {d: sum(line.count(d) for line in lines) for d in CSV_DELIMITERS}
        best = max(counts, key=lambda d: counts[d])
        return best if counts[best] else ","


# ---------------------------------------------------------------- Varaqlar va xom qatorlar


def list_sheets(path: Path, file_type: FileType) -> list[str] | None:
    if file_type == FileType.XLSX:
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()
    if file_type == FileType.XLS:
        import xlrd

        book = xlrd.open_workbook(str(path), on_demand=True)
        try:
            return list(book.sheet_names())
        finally:
            book.release_resources()
    return None


def _pick_sheet(names: list[str], wanted: str | None) -> str:
    if not names:
        raise FileParseError("Faylda varaq yo'q")
    if wanted is None:
        return names[0]
    if wanted not in names:
        raise FileParseError(f"Varaq topilmadi: {wanted}")
    return wanted


def _iter_xlsx(path: Path, sheet: str | None) -> Iterator[list[Any]]:
    from openpyxl import load_workbook

    full = path.stat().st_size <= XLSX_FULL_LOAD_MAX_BYTES
    # data_only: formulalar emas, Excel saqlagan hisoblangan qiymatlar
    wb = load_workbook(path, read_only=not full, data_only=True)
    try:
        ws = wb[_pick_sheet(list(wb.sheetnames), sheet)]
        fill: dict[tuple[int, int], Any] = {}
        if full:
            for rng in ws.merged_cells.ranges:  # type: ignore[union-attr]
                value = ws.cell(rng.min_row, rng.min_col).value
                for r in range(rng.min_row, rng.max_row + 1):
                    for c in range(rng.min_col, rng.max_col + 1):
                        fill[(r, c)] = value
        for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
            values = list(row)
            if fill:
                for c in range(len(values)):
                    if (r, c + 1) in fill:
                        values[c] = fill[(r, c + 1)]
            yield values
    finally:
        wb.close()


def _iter_xls(path: Path, sheet: str | None) -> Iterator[list[Any]]:
    import xlrd

    book = xlrd.open_workbook(str(path), formatting_info=True)
    try:
        ws = book.sheet_by_name(_pick_sheet(list(book.sheet_names()), sheet))
        fill: dict[tuple[int, int], Any] = {}
        for r0, r1, c0, c1 in ws.merged_cells:
            for r in range(r0, r1):
                for c in range(c0, c1):
                    fill[(r, c)] = (r0, c0)

        def value(r: int, c: int) -> Any:
            r, c = fill.get((r, c), (r, c))
            cell = ws.cell(r, c)
            if cell.ctype == xlrd.XL_CELL_DATE:
                return xlrd.xldate_as_datetime(cell.value, book.datemode)
            if cell.ctype == xlrd.XL_CELL_BOOLEAN:
                return bool(cell.value)
            if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                return None
            return cell.value

        for r in range(ws.nrows):
            yield [value(r, c) for c in range(ws.ncols)]
    finally:
        book.release_resources()


def _iter_csv(path: Path, encoding: str, delimiter: str) -> Iterator[list[Any]]:
    with path.open(encoding=encoding, errors="replace", newline="") as f:
        yield from csv.reader(f, delimiter=delimiter)


def is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


@dataclass
class SheetReader:
    """Sarlavha va ma'lumot qatorlarini ajratib beradi (bo'sh qatorlarsiz)."""

    path: Path
    file_type: FileType
    options: ReadOptions
    encoding: str | None = None
    delimiter: str | None = None
    header: list[Any] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.file_type in (FileType.CSV, FileType.TSV):
            self.encoding = self.options.encoding or detect_encoding(self.path)
            self.delimiter = self.options.delimiter or detect_delimiter(self.path, self.encoding, self.file_type)

    def _raw(self) -> Iterator[list[Any]]:
        if self.file_type == FileType.XLSX:
            return _iter_xlsx(self.path, self.options.sheet)
        if self.file_type == FileType.XLS:
            return _iter_xls(self.path, self.options.sheet)
        return _iter_csv(self.path, self.encoding or "utf-8", self.delimiter or ",")

    def rows(self) -> Iterator[list[Any]]:
        header_row = self.options.header_row
        skip = self.options.skip_rows
        for number, row in enumerate(self._raw(), start=1):
            if header_row and number < header_row:
                continue
            if header_row and number == header_row:
                self.header = list(row)
                continue
            if skip > 0:
                skip -= 1
                continue
            if all(is_empty(v) for v in row):
                continue
            yield list(row)


# ---------------------------------------------------------------- Ustun nomlari


def snake_case(name: str) -> str:
    cleaned = re.sub(r"[^\w]+", "_", name.strip().lower()).strip("_")
    cleaned = re.sub(r"_+", "_", cleaned)
    if cleaned and cleaned[0].isdigit():
        cleaned = f"c_{cleaned}"
    return cleaned[:63]


def clean_names(raw: list[Any]) -> list[str]:
    names: list[str] = []
    used: set[str] = set()
    for i, value in enumerate(raw, start=1):
        base = snake_case(display(value)) if not is_empty(value) else ""
        base = base or f"column_{i}"
        name, n = base, 2
        while name in used:
            name = f"{base}_{n}"
            n += 1
        used.add(name)
        names.append(name)
    return names


def display(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if value.time() != datetime.min.time() else value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


# ---------------------------------------------------------------- Qiymatlarni o'girish


def parse_number(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if not isinstance(value, str):
        return None
    s = value.strip()
    # Minglik ajratgich faqat 3 xonali guruhlar bilan qabul qilinadi: "01.02.2024" son emas
    spaced = re.sub(r"[\u00a0\u202f\u2009' ]", " ", s)
    if " " in spaced:
        if not _SPACED_RE.fullmatch(spaced):
            return None
        s = spaced.replace(" ", "")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        thousands = "." if dec == "," else ","
        int_part, _, frac = s.rpartition(dec)
        if not re.fullmatch(rf"[+-]?\d{{1,3}}(\{thousands}\d{{3}})*", int_part):
            return None
        s = int_part.replace(thousands, "") + "." + frac
    elif "," in s:
        # Bitta vergul: o'nli kasr (1250,50). Bir nechta: minglik ajratgich (1,250,000)
        if s.count(",") > 1:
            if not re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+", s):
                return None
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif s.count(".") > 1:
        if not re.fullmatch(r"[+-]?\d{1,3}(\.\d{3})+", s):
            return None
        s = s.replace(".", "")
    if not _NUMBER_RE.match(s):
        return None
    number = float(s)
    return int(number) if number.is_integer() and "." not in s and "e" not in s.lower() else number


def from_excel_serial(number: float) -> datetime | None:
    if 1 <= number < 2958466:
        return _EXCEL_EPOCH + timedelta(days=number)
    return None


def parse_datetime(value: Any, date_format: str | None) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return from_excel_serial(float(value))
    if not isinstance(value, str):
        return None
    s = value.strip()
    formats = [DATE_FORMATS[date_format]] if date_format in DATE_FORMATS else list(DATE_FORMATS.values())
    for base in formats:
        for suffix in _TIME_SUFFIXES:
            try:
                return datetime.strptime(s, base + suffix)
            except ValueError:
                continue
    if re.fullmatch(r"\d{4,6}(\.\d+)?", s):
        return from_excel_serial(float(s))
    return None


def parse_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return bool(value) if value in (0, 1) else None
    if isinstance(value, str):
        s = value.strip().lower()
        if s in _TRUE or s == "1":
            return True
        if s in _FALSE or s == "0":
            return False
    return None


def convert(value: Any, column_type: ColumnType, date_format: str | None) -> tuple[Any, bool]:
    """(qiymat, xato) - xato: bo'sh bo'lmagan qiymat turga mos kelmadi va NULL bo'ldi."""
    if is_empty(value):
        return None, False
    result: Any
    if column_type == ColumnType.NUMBER:
        result = parse_number(value)
    elif column_type == ColumnType.BOOLEAN:
        result = parse_bool(value)
    elif column_type in (ColumnType.DATE, ColumnType.DATETIME):
        parsed = parse_datetime(value, date_format)
        result = parsed.date() if parsed and column_type == ColumnType.DATE else parsed
    else:
        result = display(value)
    return result, result is None


# ---------------------------------------------------------------- Tur aniqlash


def _date_format_score(values: list[Any]) -> tuple[str | None, float, bool]:
    """Eng mos sana formati, muvaffaqiyat ulushi va vaqt qismi borligi."""
    best: tuple[str | None, float, bool] = (None, 0.0, False)
    candidates: list[str | None] = [None] if all(isinstance(v, datetime | date) for v in values) else []
    candidates += list(DATE_FORMATS)
    for fmt in candidates:
        parsed = []
        for v in values:
            if isinstance(v, int | float) and not isinstance(v, bool):
                continue  # Sonlar sana deb aniqlanmaydi (foydalanuvchi o'zi tanlaydi)
            parsed.append(parse_datetime(v, fmt))
        ok = [p for p in parsed if p is not None]
        score = len(ok) / len(values) if values else 0.0
        has_time = any(p.time() != datetime.min.time() for p in ok)
        if score > best[1]:
            best = (fmt, score, has_time)
    return best


def detect_type(values: list[Any]) -> tuple[ColumnType, str | None]:
    sample = [v for v in values if not is_empty(v)]
    if not sample:
        return ColumnType.TEXT, None
    if all(isinstance(v, bool) for v in sample) or all(
        isinstance(v, str) and v.strip().lower() in _TRUE | _FALSE for v in sample
    ):
        return ColumnType.BOOLEAN, None
    numbers = sum(1 for v in sample if not isinstance(v, datetime | date) and parse_number(v) is not None)
    if numbers / len(sample) >= DETECT_THRESHOLD:
        return ColumnType.NUMBER, None
    fmt, score, has_time = _date_format_score(sample)
    if score >= DETECT_THRESHOLD:
        return (ColumnType.DATETIME if has_time else ColumnType.DATE), fmt
    return ColumnType.TEXT, None


# ---------------------------------------------------------------- Inspect


def inspect_file(path: Path, file_type: FileType, options: ReadOptions) -> InspectResult:
    try:
        sheets = list_sheets(path, file_type)
        if sheets is not None:
            options.sheet = _pick_sheet(sheets, options.sheet)
        reader = SheetReader(path, file_type, options)
        sample: list[list[Any]] = []
        for row in reader.rows():
            sample.append(row)
            if len(sample) >= DETECT_SAMPLE_ROWS:
                break
    except FileParseError:
        raise
    except Exception as exc:  # noqa: BLE001 - buzilgan fayl: aniq xato qaytariladi
        raise FileParseError(f"Faylni o'qib bo'lmadi: {type(exc).__name__}") from exc

    header = reader.header if options.header_row else []
    width = max([len(header), *(len(r) for r in sample)], default=0)
    # Oxiridagi butunlay bo'sh ustunlar (sarlavhasi ham bo'sh) tashlanadi
    while (
        width
        and is_empty(header[width - 1] if width - 1 < len(header) else None)
        and all(is_empty(r[width - 1]) if width - 1 < len(r) else True for r in sample)
    ):
        width -= 1
    if width == 0:
        raise FileParseError("Faylda ma'lumot topilmadi")

    padded_header = [header[i] if i < len(header) else None for i in range(width)]
    names = clean_names(padded_header)
    columns = []
    for i in range(width):
        column_values = [r[i] if i < len(r) else None for r in sample]
        col_type, fmt = detect_type(column_values)
        source = display(padded_header[i]) if not is_empty(padded_header[i]) else ""
        columns.append(ColumnInfo(index=i, source_name=source, name=names[i], type=col_type, date_format=fmt))

    preview = [[_preview_value(r[i] if i < len(r) else None) for i in range(width)] for r in sample[:PREVIEW_ROWS]]
    return InspectResult(
        sheets=sheets,
        sheet=options.sheet,
        encoding=reader.encoding,
        delimiter=reader.delimiter,
        columns=columns,
        rows=preview,
    )


def _preview_value(value: Any) -> Any:
    if is_empty(value):
        return None
    if isinstance(value, bool | int | float):
        return value
    return display(value)
