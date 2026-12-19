"""Lista inicial de gêneros (fase 03). Editável depois pelo administrador (D-010, D-023)."""

from django.db import migrations
from django.utils.text import slugify

GENRES = [
    "Rock",
    "Pop",
    "MPB",
    "Samba",
    "Pagode",
    "Sertanejo",
    "Forró",
    "Funk",
    "Rap/Hip-hop",
    "Eletrônica",
    "Reggae",
    "Jazz",
    "Blues",
    "Gospel",
    "Axé",
    "Brega",
    "Indie",
    "Metal",
    "Clássica",
    "Lo-fi",
    "Outros",
]


def seed(apps, schema_editor):
    Genre = apps.get_model("profiles", "Genre")
    for name in GENRES:
        # get_or_create: rodar de novo (ou com gêneros já criados à mão) não duplica.
        Genre.objects.get_or_create(name=name, defaults={"slug": slugify(name)})


def unseed(apps, schema_editor):
    # Ao desfazer, só remove os gêneros da lista original (os criados pelo admin ficam).
    apps.get_model("profiles", "Genre").objects.filter(name__in=GENRES).delete()


class Migration(migrations.Migration):
    dependencies = [("profiles", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
