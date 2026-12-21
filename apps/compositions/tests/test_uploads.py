import pytest
from django.core.exceptions import ValidationError

from apps.compositions import uploads
from apps.compositions.models import Attachment
from apps.compositions.uploads import detect_type, validate_upload

from .files import MP3, PDF, ZIP, image_bytes, upload, wav_bytes


def code_of(name, content, category):
    with pytest.raises(ValidationError) as exc:
        validate_upload(upload(name, content), category)
    return exc.value.code


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (b"ID3\x04\x00", "mp3"),
        (b"\xff\xfb\x90\x00", "mp3"),  # MPEG-1 layer III sem ID3
        (b"\xff\xf3\x90\x00", "mp3"),  # MPEG-2 layer III
        (b"RIFF\x00\x00\x00\x00WAVE", "wav"),
        (b"RIFF\x00\x00\x00\x00WEBP", "webp"),
        (b"RIFF\x00\x00\x00\x00AVI ", None),
        (b"%PDF-1.4", "pdf"),
        (b"\x89PNG\r\n", "png"),
        (b"\xff\xd8\xff\xe0", "jpeg"),
        (b"PK\x03\x04", "zip"),
        (b"\xff\xfeo\x00i\x00", None),  # texto em UTF-16, não é MP3
        (b"\xff\xf1\x50\x80", None),  # AAC
        (b"MZ\x90\x00", None),  # .exe
        (b"\xff", None),
        (b"", None),
    ],
)
def test_detect_type(header, expected):
    assert detect_type(header) == expected


@pytest.mark.parametrize(
    ("name", "content", "category", "mime"),
    [
        ("a.mp3", MP3, "demo", "audio/mpeg"),
        ("a.WAV", wav_bytes(10), "master", "audio/wav"),
        ("a.mp3", MP3, "instrumental", "audio/mpeg"),
        ("a.wav", wav_bytes(10), "stem", "audio/wav"),
        ("a.pdf", PDF, "document", "application/pdf"),
        ("a.png", image_bytes("PNG"), "cover", "image/png"),
        ("a.jpg", image_bytes("JPEG"), "cover", "image/jpeg"),
        ("a.jpeg", image_bytes("JPEG"), "cover", "image/jpeg"),
        ("a.webp", image_bytes("WEBP"), "cover", "image/webp"),
        ("a.zip", ZIP, "daw_project", "application/zip"),
    ],
)
def test_valid_files(name, content, category, mime):
    file = upload(name, content)

    info = validate_upload(file, category)

    assert info.mime == mime and info.extension == name[1:].lower()
    assert file.read() == content  # volta ao início, pronto para gravar


def test_every_category_has_rules():
    assert set(uploads.CATEGORY_TYPES) == set(Attachment.Category)


@pytest.mark.parametrize("name", ["virus.exe", "sem_extensao", "a.mp3.txt"])
def test_unknown_extension(name):
    file = upload("x.mp3")
    file.name = name
    with pytest.raises(ValidationError) as exc:
        validate_upload(file, "demo")
    assert exc.value.code == "invalid_extension"


def test_extension_and_signature_must_agree():
    assert code_of("texto.mp3", b"apenas um texto qualquer", "demo") == "mismatch"
    assert code_of("a.mp3", wav_bytes(10), "demo") == "mismatch"
    assert code_of("a.jpg", image_bytes("PNG"), "cover") == "mismatch"


@pytest.mark.parametrize(
    ("name", "content", "category"),
    [("a.pdf", PDF, "demo"), ("a.mp3", MP3, "cover"), ("a.zip", ZIP, "document")],
)
def test_category_must_accept_the_type(name, content, category):
    assert code_of(name, content, category) == "wrong_category"


def test_size_limit_is_inclusive(settings):
    settings.MAX_UPLOAD_BYTES = len(MP3)

    validate_upload(upload("a.mp3", MP3), "demo")
    assert code_of("a.mp3", MP3 + b"\x00", "demo") == "too_large"


def test_default_limit_is_100_mb(settings):
    assert settings.MAX_UPLOAD_BYTES == 100 * 1024 * 1024


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_truncated_image_is_rejected(fmt):
    content = image_bytes(fmt)
    extension = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}[fmt]

    assert code_of(f"a.{extension}", content[: len(content) // 2], "cover") == "invalid_image"


def test_huge_image_is_rejected_before_decoding(monkeypatch):
    monkeypatch.setattr(uploads, "MAX_PIXELS", 100)

    assert code_of("a.png", image_bytes(), "cover") == "too_many_pixels"
