from django.db import migrations


def create_operator_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name="Operateur")


class Migration(migrations.Migration):
    dependencies = [
        ("sensors", "0002_accusereception"),
    ]

    operations = [
        migrations.RunPython(create_operator_group, migrations.RunPython.noop),
    ]
