from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0032_daily_take_mode"),
    ]

    operations = [
        migrations.AddField(
            model_name="customerdailyentry",
            name="exchange_rate",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Shillings given for each dollar caught on this deposit.",
                max_digits=12,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="customerdailyentry",
            name="shillings",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=16,
            ),
        ),
    ]
