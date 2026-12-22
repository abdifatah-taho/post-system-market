from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0039_supplier_opening_balance"),
    ]

    operations = [
        migrations.AddField(
            model_name="sizecarton",
            name="buy_cost",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="What you paid for one carton of this size.",
                max_digits=12,
            ),
        ),
    ]
