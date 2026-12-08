"""圖片的落地與讀取。"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from app import config


def save_image(content: bytes) -> str:
    """把圖片寫到 data/images，回傳相對路徑。"""
    name = f"{uuid4().hex}{config.IMAGE_SUFFIX}"
    path = config.IMAGE_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return f"data/images/{name}"


def delete_image(image_path: str) -> None:
    """刪除題目照片；只認檔名，避免刪到圖片目錄以外的檔案。

    匯入的題目沒有照片（`image_path` 是空字串），沒有東西可刪。
    """
    if not image_path:
        return
    (config.IMAGE_DIR / Path(image_path).name).unlink(missing_ok=True)
