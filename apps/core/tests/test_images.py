import io
import struct
import zlib

import pytest
from django import forms
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.core import images
from apps.core.images import ProcessedImageField, delete_replaced_file, process_image
from apps.core.tests.imaging import image_bytes, upload


def _open(content_file):
    return Image.open(io.BytesIO(content_file.read()))


@pytest.mark.parametrize(
    ("name", "fmt", "ext"),
    [
        ("foto.jpg", "JPEG", ".jpg"),
        ("foto.JPEG", "JPEG", ".jpg"),
        ("a.png", "PNG", ".png"),
        ("a.webp", "WEBP", ".webp"),
    ],
)
def test_accepts_supported_formats_and_renames(name, fmt, ext):
    result = process_image(upload(name, fmt))

    assert result.name.endswith(ext)
    assert "foto" not in result.name and len(result.name) == 32 + len(ext)  # UUID
    assert _open(result).format == fmt


def test_resizes_to_512_on_longest_side_keeping_ratio():
    result = process_image(upload(size=(2000, 1000)))

    assert _open(result).size == (512, 256)


def test_small_images_are_not_enlarged():
    result = process_image(upload(size=(100, 80)))

    assert _open(result).size == (100, 80)


def test_exif_metadata_is_removed():
    original = Image.open(io.BytesIO(image_bytes(exif_make="CameraSecreta")))
    assert original.getexif().get(0x010F) == "CameraSecreta"

    result = process_image(upload(exif_make="CameraSecreta"))

    assert dict(_open(result).getexif()) == {}


def test_fake_image_is_rejected():
    fake = SimpleUploadedFile("virus.jpg", b"MZ\x90\x00 isto e um executavel", "image/jpeg")

    with pytest.raises(ValidationError) as exc:
        process_image(fake)

    assert exc.value.code == "invalid_image"


def test_extension_must_match_content():
    png_named_jpg = SimpleUploadedFile("foto.jpg", image_bytes("PNG"), "image/jpeg")

    with pytest.raises(ValidationError) as exc:
        process_image(png_named_jpg)

    assert exc.value.code == "mismatch"


@pytest.mark.parametrize("name", ["foto.gif", "foto.exe", "foto", "foto.svg"])
def test_unsupported_extension(name):
    with pytest.raises(ValidationError) as exc:
        process_image(SimpleUploadedFile(name, image_bytes(), "image/jpeg"))

    assert exc.value.code == "invalid_extension"


def test_file_too_large():
    big = SimpleUploadedFile("foto.jpg", image_bytes(), "image/jpeg")
    big.size = 2 * 1024 * 1024 + 1

    with pytest.raises(ValidationError) as exc:
        process_image(big)

    assert exc.value.code == "too_large"
    assert "2,0" in str(exc.value.messages[0]) or "2.0" in str(exc.value.messages[0])


def test_too_many_pixels(monkeypatch):
    monkeypatch.setattr(images, "MAX_PIXELS", 100)

    with pytest.raises(ValidationError) as exc:
        process_image(upload(size=(20, 20)))

    assert exc.value.code == "too_many_pixels"


def test_rgba_jpeg_like_input_is_converted():
    # Uma imagem com transparência gravada como JPEG precisa virar RGB.
    buffer = io.BytesIO()
    Image.new("CMYK", (50, 50)).save(buffer, format="JPEG")
    result = process_image(SimpleUploadedFile("cmyk.jpg", buffer.getvalue(), "image/jpeg"))

    assert _open(result).mode == "RGB"


class ImageForm(forms.Form):
    photo = ProcessedImageField(required=False)


def test_field_processes_upload_and_keeps_help_text():
    form = ImageForm(data={}, files={"photo": upload()})

    assert form.is_valid()
    assert isinstance(form.cleaned_data["photo"], ContentFile)
    assert "2 MB" in str(form.fields["photo"].help_text)
    assert form.fields["photo"].widget.attrs["accept"] == ".jpeg,.jpg,.png,.webp"


def test_field_reports_invalid_upload():
    fake = SimpleUploadedFile("x.jpg", b"nada", "image/jpeg")
    form = ImageForm(data={}, files={"photo": fake})

    assert not form.is_valid()
    assert "photo" in form.errors


def test_field_without_upload_returns_initial():
    field = ProcessedImageField(required=False)

    assert field.clean(None, "profiles/avatars/antigo.jpg") == "profiles/avatars/antigo.jpg"


def test_delete_replaced_file(settings):
    old = default_storage.save("profiles/avatars/antigo.jpg", ContentFile(b"x"))

    class Field:
        name = "profiles/avatars/novo.jpg"
        storage = default_storage

    delete_replaced_file(old, Field())

    assert not default_storage.exists(old)


def test_delete_replaced_file_keeps_unchanged():
    old = default_storage.save("profiles/avatars/igual.jpg", ContentFile(b"x"))

    class Field:
        name = old
        storage = default_storage

    delete_replaced_file(old, Field())
    delete_replaced_file("", Field())

    assert default_storage.exists(old)


def test_decompression_bomb_is_a_form_error_and_not_a_crash():
    """Muito acima do teto, é o próprio Pillow que recusa, com um erro fora de `OSError`."""

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", 30_000, 30_000, 8, 2, 0, 0, 0)
    content = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b""))
        + chunk(b"IEND", b"")
    )

    with pytest.raises(ValidationError) as caught:
        process_image(SimpleUploadedFile("bomba.png", content))

    assert caught.value.code == "invalid_image"
