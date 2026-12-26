"""Small re-encoded photos, served only by the associated public record."""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from flask import current_app, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError


def folder():
    return Path(current_app.instance_path) / "pictures"


def store_picture(field, max_side):
    if not field.data or not field.data.filename:
        return None
    raw = field.data.read()
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("单张图片不能超过 4 MiB。")
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 12_000_000 or getattr(
                image, "is_animated", False
            ):
                raise ValueError("请选择不超过 1200 万像素的静态图片。")
            image.thumbnail((max_side, max_side))
            oriented = ImageOps.exif_transpose(image).convert("RGBA")
            canvas = Image.new("RGB", oriented.size, "white")
            canvas.paste(oriented, mask=oriented.getchannel("A"))
    except (
        Image.DecompressionBombError,
        UnidentifiedImageError,
        OSError,
        SyntaxError,
    ) as error:
        raise ValueError("无法识别图片，请提供有效的 PNG、JPEG 或 WebP。") from error
    path = folder()
    path.mkdir(parents=True, exist_ok=True)
    name = uuid4().hex + ".jpg"
    canvas.save(path / name, "JPEG", quality=86, optimize=True)
    return name


def picture_response(filename):
    return send_from_directory(folder(), filename, mimetype="image/jpeg")
