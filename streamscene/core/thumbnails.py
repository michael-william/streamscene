"""Small previews of rendered posts, as data URLs.

They travel inside the signed-in page state on purpose: family photos get no public URL.
"""

import base64
import io
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import Image

logger = logging.getLogger(__name__)


@lru_cache(maxsize=256)
def _encode(path: str, mtime: float, width: int) -> str:
    with Image.open(path) as img:
        img = img.convert("RGB")
        img.thumbnail((width, width), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, "WEBP", quality=80)
    return "data:image/webp;base64," + base64.b64encode(buffer.getvalue()).decode()


def post_thumbnail(image_path: Optional[str], width: int = 560) -> str:
    """Data URL for a rendered post, or "" when it has no readable render."""
    if not image_path:
        return ""
    try:
        return _encode(image_path, Path(image_path).stat().st_mtime, width)
    except OSError as e:
        logger.warning(f"No thumbnail for {image_path}: {e}")
        return ""
