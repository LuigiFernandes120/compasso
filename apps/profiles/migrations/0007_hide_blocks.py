from django.db import migrations

BLOCKS = ("show_photo", "show_bio", "show_genres", "show_discography", "show_links")


def hide_blocks(apps, schema_editor):
    """
    Os perfis anteriores à fase 18 nasceram com os blocos ligados, antes de existir tela para
    escolher. Sem isto, publicar um deles mostraria tudo de uma vez.
    """
    artists = apps.get_model("profiles", "ArtistProfile")._base_manager
    artists.filter(is_public=False).update(**dict.fromkeys(BLOCKS, False))


class Migration(migrations.Migration):
    dependencies = [("profiles", "0006_public_pages")]

    operations = [migrations.RunPython(hide_blocks, migrations.RunPython.noop)]
