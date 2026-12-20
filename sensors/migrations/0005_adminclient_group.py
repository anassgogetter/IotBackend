from django.db import migrations


def create_admin_client_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name="AdminClient")


class Migration(migrations.Migration):
    dependencies = [
        ("sensors", "0004_operatorassignment"),
    ]

    operations = [
        migrations.RunPython(create_admin_client_group, migrations.RunPython.noop),
    ]
