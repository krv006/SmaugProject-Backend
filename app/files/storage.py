"""Fayl saqlash joylari (web root'dan tashqarida, STORAGE_DIR ichida).

storage/uploads/{file_id}/   asl fayl(lar)
storage/duckdb/{file_id}.duckdb   import qilingan jadval ("data")

TZ'da bitta files.duckdb ko'rsatilgan. Har bir jadval alohida faylda: DuckDB faylga bir vaqtda faqat bitta
jarayon yoza oladi va yozish paytida boshqa jarayon uni o'qiy olmaydi. Alohida fayl import paytida
qolgan jadvallarni ochiq qoldiradi; jadval yangilanishi yangi faylni atomik almashtirish bilan bo'ladi.
"""

import shutil
import uuid
from pathlib import Path

from app.core.config import settings

DUCKDB_TABLE = "data"


def storage_root() -> Path:
    return Path(settings.STORAGE_DIR).resolve()


def upload_dir(file_id: uuid.UUID) -> Path:
    return storage_root() / "uploads" / str(file_id)


def duckdb_path(file_id: uuid.UUID) -> Path:
    return storage_root() / "duckdb" / f"{file_id}.duckdb"


def resolve(relative: str) -> Path:
    path = (storage_root() / relative).resolve()
    if storage_root() not in path.parents:
        raise ValueError("Storage'dan tashqaridagi yo'l")
    return path


def relative(path: Path) -> str:
    return path.resolve().relative_to(storage_root()).as_posix()


def remove_file_data(file_id: uuid.UUID) -> None:
    shutil.rmtree(upload_dir(file_id), ignore_errors=True)
    for path in (duckdb_path(file_id), duckdb_path(file_id).with_suffix(".duckdb.wal")):
        path.unlink(missing_ok=True)
