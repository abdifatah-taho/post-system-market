from django.db import migrations, models


ACCOUNTS = ["Saad", "eDahab", "Cash"]


def seed_accounts(apps, schema_editor):
    Supplier = apps.get_model("kayd_store", "Supplier")
    Supplier.objects.exclude(name__in=ACCOUNTS).delete()
    for name in ACCOUNTS:
        Supplier.objects.get_or_create(name=name)


def remove_accounts(apps, schema_editor):
    Supplier = apps.get_model("kayd_store", "Supplier")
    Supplier.objects.filter(name__in=ACCOUNTS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0003_supplier"),
    ]

    operations = [
        migrations.RunPython(seed_accounts, remove_accounts),
        migrations.AlterField(
            model_name="supplier",
            name="name",
            field=models.CharField(max_length=180, unique=True),
        ),
    ]
