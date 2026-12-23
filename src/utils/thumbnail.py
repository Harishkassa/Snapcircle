import os
from uuid import uuid4

from PIL import Image, ImageOps

THUMBNAIL_SIZE = 400   # longest side, in pixels


def make_thumbnail(source: str, target: str) -> None:
    """Save a small JPEG copy of the whole photo (not cropped, never enlarged)."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with Image.open(source) as image:
        image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        small = ImageOps.exif_transpose(image).convert("RGB")   # phone photos store their rotation separately

    # Written under a temporary name first, so another request never reads a half-written file
    temporary = f"{target}.{uuid4().hex}.tmp"
    small.save(temporary, "JPEG", quality=80)
    os.replace(temporary, target)
