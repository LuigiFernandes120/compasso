"""Arquivos mínimos e válidos de cada tipo aceito, para os testes de envio."""

import io
import wave

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def wav_bytes(frames=8000):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(b"\x01\x02" * frames)
    return output.getvalue()


def image_bytes(fmt="PNG"):
    output = io.BytesIO()
    Image.effect_noise((64, 64), 50).convert("RGB").save(output, format=fmt)
    return output.getvalue()


MP3 = b"ID3\x04" + b"\x00" * 200
PDF = b"%PDF-1.7\n" + b"x" * 50
ZIP = b"PK\x03\x04" + b"\x00" * 50


def upload(name="demo.mp3", content=MP3):
    # O tipo informado é falso de propósito: o servidor não pode confiar nele.
    return SimpleUploadedFile(name, content, content_type="text/html")
