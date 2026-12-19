"""Gera imagens em memória para os testes de upload (não é um módulo de teste)."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def image_bytes(fmt="JPEG", size=(800, 600), color=(124, 92, 255), exif_make=None):
    mode = "RGBA" if fmt == "PNG" else "RGB"
    image = Image.new(mode, size, color if mode == "RGB" else (*color, 255))
    buffer = io.BytesIO()
    kwargs = {}
    if exif_make:
        exif = Image.Exif()
        exif[0x010F] = exif_make  # tag "Make" (fabricante da câmera)
        kwargs["exif"] = exif.tobytes()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def upload(name="foto.jpg", fmt="JPEG", **kwargs):
    content_types = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
    return SimpleUploadedFile(
        name, image_bytes(fmt, **kwargs), content_type=content_types.get(fmt, "image/jpeg")
    )
