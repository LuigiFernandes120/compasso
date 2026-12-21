"""Plataformas iniciais (D-040). Editáveis depois pelo administrador."""

from django.db import migrations

# slug: (nome, ícone do Bootstrap Icons). Deezer e SoundCloud não têm ícone próprio lá.
PLATFORMS = {
    "spotify": ("Spotify", "spotify"),
    "youtube_music": ("YouTube Music", "youtube"),
    "apple_music": ("Apple Music", "apple-music"),
    "deezer": ("Deezer", "soundwave"),
    "amazon_music": ("Amazon Music", "amazon"),
    "soundcloud": ("SoundCloud", "cloud"),
}


def seed(apps, schema_editor):
    Platform = apps.get_model("streaming", "Platform")
    for slug, (name, icon) in PLATFORMS.items():
        # get_or_create: rodar de novo não duplica nem desfaz uma edição do admin.
        Platform.objects.get_or_create(slug=slug, defaults={"name": name, "icon": icon})


def unseed(apps, schema_editor):
    # Ao desfazer, só remove as da lista original (as criadas pelo admin ficam).
    apps.get_model("streaming", "Platform").objects.filter(slug__in=PLATFORMS).delete()


class Migration(migrations.Migration):
    dependencies = [("streaming", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
