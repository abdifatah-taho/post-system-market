from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0033_pill_exchange_rate"),
    ]

    operations = [
        migrations.AddField(
            model_name="customerdailyplan",
            name="daily_shillings",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="Somaliland shillings given each day they come.",
                max_digits=16,
            ),
        ),
    ]
