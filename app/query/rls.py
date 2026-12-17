"""Qator darajasidagi xavfsizlik (RLS) qo'llanish nuqtasi.

TZ v2 bo'yicha RLS so'rov kompilyatsiyasining eng oxirgi qatlami: dashboard filtrlari, tanlovlar va drill'dan
keyin. Har bir jadval manbasi shu yerdan o'tadi va qaytgan shartlar bilan cheklangan ichki so'rovga
almashtiriladi, shuning uchun foydalanuvchi filtrlari RLS'ni hech qachon kengaytira olmaydi.

1-bosqichda siyosatlar yo'q: hook bo'sh ro'yxat qaytaradi. 4-bosqichda user_attributes va rls_policies
asosida shartlar shu funksiyada quriladi (atribut bo'lmasa 1=0). Kesh kaliti SQL matnidan olinadi, shartlar
SQL'ga qo'shilgani uchun turli foydalanuvchilar keshi avtomatik ajraladi.
"""

from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement, FromClause

from app.datasources.models import DbTable
from app.users.models import User


def table_clauses(db: Session, user: User, table: DbTable, source: FromClause) -> list[ColumnElement[bool]]:
    """Foydalanuvchiga shu jadvalda ruxsat etilgan qatorlar sharti; bo'sh ro'yxat: cheklov yo'q."""
    return []
