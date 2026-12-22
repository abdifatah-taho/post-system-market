from decimal import Decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def seed_settings(apps, schema_editor):
    ShopSettings = apps.get_model("kayd_store", "ShopSettings")
    ShopSettings.objects.get_or_create(
        pk=1,
        defaults={
            "shop_name": "Kayd Store",
            "currency_code": "USD",
            "currency_symbol": "$",
        },
    )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0012_shift"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ShopSettings",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("shop_name", models.CharField(default="Kayd Store", max_length=120)),
                ("currency_code", models.CharField(default="USD", max_length=3)),
                ("currency_symbol", models.CharField(default="$", max_length=8)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name_plural": "shop settings",
            },
        ),
        migrations.CreateModel(
            name="StaffProfile",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "role",
                    models.CharField(
                        choices=[("owner", "Owner"), ("cashier", "Cashier")],
                        default="cashier",
                        max_length=20,
                    ),
                ),
                ("can_pos", models.BooleanField(default=True)),
                ("can_purchases", models.BooleanField(default=False)),
                ("can_expenses", models.BooleanField(default=False)),
                ("can_inventory", models.BooleanField(default=False)),
                ("can_products", models.BooleanField(default=False)),
                ("can_accounts", models.BooleanField(default=False)),
                ("can_suppliers", models.BooleanField(default=False)),
                ("can_settings", models.BooleanField(default=False)),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="staff_profile",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["user__username"],
            },
        ),
        migrations.RunPython(seed_settings, noop),
    ]
