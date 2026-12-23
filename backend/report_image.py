"""Validate and re-encode one feedback image."""
import base64
import binascii
from io import BytesIO
from threading import BoundedSemaphore
from PIL import Image, ImageOps

MAX_IMAGE = 5 * 1024 * 1024
MAX_ENCODED = 4 * ((MAX_IMAGE + 2) // 3)
MAX_TOTAL = 128 * 1024 * 1024
MAX_PIXELS = 16_000_000
SLOT = BoundedSemaphore(1)


class ImageInvalid(ValueError):
    pass


class ImageBusy(Exception):
    pass


def normalize_image(encoded):
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= MAX_ENCODED:
        raise ImageInvalid()
    if not SLOT.acquire(blocking=False):
        raise ImageBusy()
    try:
        content = base64.b64decode(encoded, validate=True)
        if not 1 <= len(content) <= MAX_IMAGE:
            raise ImageInvalid()
        with Image.open(BytesIO(content), formats=('PNG', 'JPEG', 'WEBP')) as image:
            if not image.width or not image.height or image.width * image.height > MAX_PIXELS or getattr(image, 'is_animated', False):
                raise ImageInvalid()
            image.load()
            corrected = ImageOps.exif_transpose(image)
            corrected.thumbnail((2048, 2048))
            rgba = corrected.convert('RGBA')
            rgb = Image.new('RGB', rgba.size, 'white')
            rgb.paste(rgba, mask=rgba.getchannel('A'))
            stream = BytesIO()
            rgb.save(stream, format='WEBP', quality=90)
            normalized = stream.getvalue()
        if not normalized or len(normalized) > MAX_IMAGE:
            raise ImageInvalid()
        return normalized
    except (binascii.Error, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageInvalid() from exc
    finally:
        SLOT.release()
