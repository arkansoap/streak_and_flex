"""
Séances en étapes Garmin : la banque à soi et les séances du plan reçoivent les champs Garmin
qu'elles disent déjà (échauffement, retour au calme, nage et matériel nommés en natation).

Passe par `steps.garmin_ready`, qui ne remplit que des champs vides : relancer ne change rien.
Les séances d'origine (`catalog.py`) n'ont rien en base, elles passent par la même fonction au
chargement. Retour arrière : rien à défaire, les nouveaux champs sont ignorés par l'ancien code.
"""

from django.db import migrations


def convert(apps, schema_editor):
    from training.blocks import Block
    from training.steps import garmin_ready

    for name in ("Template", "Session"):
        model = apps.get_model("training", name)
        for row in model.objects.exclude(blocks=[]).only("id", "role", "blocks"):
            items = [Block.of(b) for b in row.blocks]
            ready = [b.to_dict() for b in garmin_ready(items, row.role)]
            if ready != row.blocks:
                row.blocks = ready
                row.save(update_fields=["blocks"])


class Migration(migrations.Migration):
    dependencies = [("training", "0007_swimrun")]

    operations = [migrations.RunPython(convert, migrations.RunPython.noop)]
