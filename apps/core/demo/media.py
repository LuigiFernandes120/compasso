"""
Arquivos da demonstração, gerados na hora: nada binário vai para o repositório.

São pequenos, mas de verdade: passam pela mesma validação dos envios (assinatura, imagem que
abre) e tocam no player.
"""

import io
import math
import wave
from array import array

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont, ImageOps

RATE = 22050
# Lá menor pentatônica, em Hz: qualquer sequência soa bem.
SCALE = (220.0, 261.63, 293.66, 329.63, 392.0, 440.0)
# Pares de cores da identidade visual (AGENTS.md §4).
PALETTES = (
    ("#0F1226", "#7C5CFF"),
    ("#7C5CFF", "#2DD4BF"),
    ("#0F1226", "#2DD4BF"),
    ("#3D2A99", "#F59E0B"),
)


def tone(rng, name: str, seconds: float) -> ContentFile:
    """WAV mono de 16 bits com uma melodia curta de senoides."""
    note_size = RATE // 4
    samples = array("h")
    for _note in range(max(1, round(seconds * 4))):
        step = 2 * math.pi * rng.choice(SCALE) / RATE
        # A nota morre até o fim, para não estalar na emenda com a próxima.
        samples.extend(
            int(9000 * (1 - i / note_size) * math.sin(step * i)) for i in range(note_size)
        )
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(RATE)
        audio.writeframes(samples.tobytes())
    return ContentFile(output.getvalue(), name=name)


def picture(rng, name: str, text: str, *, side: int = 600, centered=False) -> ContentFile:
    """PNG quadrado: gradiente com o texto no rodapé (capas) ou no meio, grande (fotos)."""
    dark, light = rng.choice(PALETTES)
    gradient = Image.linear_gradient("L").rotate(rng.choice((0, 90, 180))).resize((side, side))
    image = ImageOps.colorize(gradient, dark, light)
    draw = ImageDraw.Draw(image)
    for _ring in range(3):
        x, y, radius = (rng.randrange(side), rng.randrange(side), rng.randrange(60, side // 2))
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline="white", width=3)
    # As fotos aparecem num círculo: o texto do rodapé seria cortado.
    place, anchor, size = (
        ((side // 2, side // 2), "mm", side // 2)
        if centered
        else ((side // 14, side - side // 10), "ls", side // 9)
    )
    # Contorno escuro: o texto precisa ser lido sobre qualquer ponto do gradiente.
    draw.text(
        place,
        text,
        anchor=anchor,
        font=ImageFont.load_default(size=size),
        fill="white",
        stroke_width=max(2, side // 150),
        stroke_fill="#0F1226",
    )
    return _save(image, name, "PNG")


def document(name: str, lines) -> ContentFile:
    """PDF de uma página, com aviso de que é fictício."""
    page = Image.new("RGB", (620, 877), "white")
    draw = ImageDraw.Draw(page)
    text = "\n\n".join([*lines, "Documento fictício, sem valor."])
    draw.multiline_text((60, 80), text, font=ImageFont.load_default(size=20), fill="#0F1226")
    return _save(page, name, "PDF")


def _save(image, name: str, fmt: str) -> ContentFile:
    output = io.BytesIO()
    image.save(output, format=fmt)
    return ContentFile(output.getvalue(), name=name)
