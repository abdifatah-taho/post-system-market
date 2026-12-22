# Generated manually — only shop_phone / shop_name defaults. Do not expand.

from django.db import migrations, models


def seed_shop_contacts(apps, schema_editor):
    ShopSettings = apps.get_model("kayd_store", "ShopSettings")
    Account = apps.get_model("kayd_store", "Account")
    shop, _ = ShopSettings.objects.get_or_create(
        pk=1,
        defaults={
            "shop_name": "Kayd Super Store",
            "shop_phone": "0634774810",
            "currency_code": "USD",
            "currency_symbol": "$",
        },
    )
    ShopSettings.objects.filter(pk=shop.pk).update(
        shop_name="Kayd Super Store",
        shop_phone="0634774810",
    )
    Account.objects.filter(name="Saad").update(phone="437562")
    Account.objects.filter(name="eDahab").update(phone="659400001")


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0015_customer_opening_balance"),
    ]

    operations = [
        migrations.AddField(
            model_name="shopsettings",
            name="shop_phone",
            field=models.CharField(blank=True, default="", max_length=40),
        ),
        migrations.AlterField(
            model_name="shopsettings",
            name="shop_name",
            field=models.CharField(default="Kayd Super Store", max_length=120),
        ),
        migrations.RunPython(seed_shop_contacts, noop),
    ]
