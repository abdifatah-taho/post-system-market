from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0034_daily_shillings"),
    ]

    operations = [
        migrations.AddField(
            model_name="customerdailyentry",
            name="source",
            field=models.ForeignKey(
                blank=True,
                help_text="The deposit this payment came from, so its rate stays its own.",
                null=True,
                on_delete=models.PROTECT,
                related_name="payouts",
                to="kayd_store.customerdailyentry",
            ),
        ),
    ]
