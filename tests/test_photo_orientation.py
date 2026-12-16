"""Phone photos carry their rotation in an EXIF tag; it must reach the pixels."""

import io
from uuid import uuid4

import pytest
from PIL import Image

from streamscene.core import streams, uploads
from streamscene.core.image_renderer import ImageRenderer

RED, BLUE = (255, 0, 0), (0, 0, 255)
EXIF_ORIENTATION = 0x0112


@pytest.fixture
def phone_photo():
    """Upright: 300x400, red above blue. Stored: rotated 90 degrees, tagged 6."""
    upright = Image.new("RGB", (300, 400), RED)
    upright.paste(BLUE, (0, 200, 300, 400))
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6
    buffer = io.BytesIO()
    upright.transpose(Image.Transpose.ROTATE_90).save(buffer, "JPEG", quality=95, exif=exif)
    return buffer.getvalue()


def is_red(pixel):
    return pixel[0] > 200 and pixel[2] < 60


def is_blue(pixel):
    return pixel[2] > 200 and pixel[0] < 60


def test_frame_shows_portrait_photo_upright(phone_photo):
    frame = ImageRenderer().render_picture_post(
        image=Image.open(io.BytesIO(phone_photo)), text_content="Hi",
        stream_name="Family", author_name="Ann",
    )
    # Photo area is x 40-480, y 100-440, so its centre is (260, 270)
    assert is_red(frame.getpixel((260, 170)))
    assert is_blue(frame.getpixel((260, 370)))
    assert frame.getpixel((80, 270)) == (255, 255, 255)  # empty beside a portrait


def test_saved_upload_is_upright(phone_photo, tmp_path, monkeypatch):
    monkeypatch.setattr(streams, "UPLOADS_DIR", tmp_path)
    with Image.open(streams.save_uploaded_image(phone_photo, uuid4())) as img:
        assert img.size == (300, 400)
        assert is_red(img.getpixel((150, 50)))


def test_profile_picture_is_upright(phone_photo, tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "UPLOAD_BASE_PATH", str(tmp_path))
    source = tmp_path / "photo.jpg"
    source.write_bytes(phone_photo)
    saved = uploads.save_profile_picture(uuid4(), str(source))
    with Image.open(tmp_path / saved) as img:
        assert is_red(img.getpixel((img.width // 2, 10)))
        assert is_blue(img.getpixel((img.width // 2, img.height - 10)))
