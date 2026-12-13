"""So'rov natijasini CSV yoki XLSX faylga aylantirish.

Formula injection'dan himoya: matn qiymati =, +, -, @ bilan boshlansa, CSV'da oldiga ' qo'yiladi,
XLSX'da esa katak aniq matn turida yoziladi (formula bo'lib bajarilmaydi).
"""

import csv
import io
import re
import unicodedata
from datetime import date, datetime
from typing import Any, Literal
from urllib.parse import quote

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from app.datasources.models import SemanticType
from app.query.schemas import RunOut

ExportFormat = Literal["csv", "xlsx"]

MEDIA_TYPES: dict[str, str] = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# OpenAPI: javob fayl, JSON emas
EXPORT_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Fayl (Content-Disposition: attachment)",
        "content": {"text/csv": {}, MEDIA_TYPES["xlsx"]: {}},
    }
}
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def to_csv(result: RunOut) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([_csv_value(c.name) for c in result.columns])
    for row in result.rows:
        writer.writerow([_csv_value(v) for v in row])
    # BOM: Excel UTF-8'ni (kirill, o'zbek harflari) to'g'ri ochishi uchun
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def _excel_value(value: Any, semantic: SemanticType) -> Any:
    if isinstance(value, str) and semantic in (SemanticType.DATE, SemanticType.DATETIME):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return value
        if semantic == SemanticType.DATE and len(value) == 10:
            return parsed.date()
        return parsed.replace(tzinfo=None)  # Excel vaqt zonasini saqlamaydi
    if isinstance(value, list | dict):
        return str(value)
    return value


def to_xlsx(result: RunOut, sheet_name: str = "Natija") -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(_sheet_title(sheet_name))

    def cell(value: Any) -> WriteOnlyCell:
        if isinstance(value, str):
            item = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
            item.data_type = "s"  # "=..." formula emas, matn
            return item
        item = WriteOnlyCell(sheet, value=value)
        if isinstance(value, datetime):
            item.number_format = "DD.MM.YYYY HH:MM:SS"
        elif isinstance(value, date):
            item.number_format = "DD.MM.YYYY"
        return item

    sheet.append([cell(c.name) for c in result.columns])
    types = [c.type for c in result.columns]
    for row in result.rows:
        sheet.append([cell(_excel_value(v, t)) for v, t in zip(row, types, strict=False)])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _sheet_title(name: str) -> str:
    return re.sub(r"[\[\]:*?/\\]", "_", name)[:31] or "Natija"


def content_disposition(name: str, fmt: str) -> str:
    """Asl nom (kirill ham) filename* da, ASCII nusxasi filename da."""
    base = re.sub(r"[\x00-\x1f\"\\/:*?<>|]+", "_", name).strip(" ._") or "natija"
    base = base[:100]
    ascii_name = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    ascii_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", ascii_name).strip(" ._") or "natija"
    return f"attachment; filename=\"{ascii_name}.{fmt}\"; filename*=UTF-8''{quote(base)}.{fmt}"


def render(result: RunOut, fmt: ExportFormat, name: str) -> bytes:
    return to_csv(result) if fmt == "csv" else to_xlsx(result, name)
