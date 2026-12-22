from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0014_product_fill"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="opening_balance",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="What this customer already owed before Kayd Store (from your old book).",
                max_digits=14,
            ),
        ),
    ]
