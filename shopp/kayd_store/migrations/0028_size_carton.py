from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0027_shift"),
    ]

    operations = [
        migrations.AddField(
            model_name="productstocksize",
            name="pieces_per_carton",
            field=models.PositiveIntegerField(
                default=1,
                help_text="How many bottles are in one carton of this size. 1 means you sell the piece only.",
            ),
        ),
        migrations.AddField(
            model_name="productstocksize",
            name="carton_price",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="Price of one full carton of this size. It is its own price.",
                max_digits=12,
            ),
        ),
    ]
