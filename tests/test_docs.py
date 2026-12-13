"""API hujjatlari koddan orqada qolmasligini tekshiradi.

Hujjat fayllari `api-docs` branch'ida saqlanadi: `docs/` bo'lmasa, fayl tekshiruvlari o'tkazib yuboriladi.
"""

import json

import pytest

from app.core.config import settings
from app.core.export_openapi import OPENAPI_PATH, render_openapi
from app.main import app

API_MD = OPENAPI_PATH.parent / "API.md"

needs_docs = pytest.mark.skipif(not API_MD.exists(), reason="docs/ faqat api-docs branch'ida")


def _operations() -> list[tuple[str, str, dict]]:
    return [
        (method.upper(), path, operation)
        for path, operations in app.openapi()["paths"].items()
        for method, operation in operations.items()
    ]


def test_openapi_uses_app_error_format() -> None:
    for method, path, operation in _operations():
        for code in ("422", "default"):
            schema = operation["responses"][code]["content"]["application/json"]["schema"]
            assert schema["$ref"].endswith("/ErrorResponse"), f"{method} {path} {code}"


@needs_docs
def test_openapi_file_is_up_to_date() -> None:
    message = "docs/openapi.json eskirgan: python -m app.core.export_openapi"
    assert json.loads(OPENAPI_PATH.read_text(encoding="utf-8")) == json.loads(render_openapi()), message


@needs_docs
def test_every_operation_is_documented() -> None:
    text = API_MD.read_text(encoding="utf-8")
    missing = [
        f"{method} {path}"
        for method, path, _ in _operations()
        if f"### {method} {path.removeprefix(settings.API_PREFIX)}\n" not in text
    ]
    assert not missing, f"docs/API.md da yo'q: {missing}"
