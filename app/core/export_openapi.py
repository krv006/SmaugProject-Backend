"""OpenAPI sxemasini docs/openapi.json ga yozadi (frontend mijozini generatsiya qilish uchun).

python -m app.core.export_openapi
"""

import json
from pathlib import Path

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"


def render_openapi() -> str:
    from app.main import app

    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    content = render_openapi()  # import vaqtida loglar stdout'ga chiqishi mumkin, shuning uchun faylga yozamiz
    OPENAPI_PATH.parent.mkdir(exist_ok=True)
    OPENAPI_PATH.write_text(content, encoding="utf-8")
    print(f"Yozildi: {OPENAPI_PATH}")
