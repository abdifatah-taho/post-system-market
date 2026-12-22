from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0038_staff_customers_reports"),
    ]

    operations = [
        migrations.AddField(
            model_name="supplier",
            name="opening_balance",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="What you already owed this supplier before Kayd Store (from your old book).",
                max_digits=14,
            ),
        ),
    ]
