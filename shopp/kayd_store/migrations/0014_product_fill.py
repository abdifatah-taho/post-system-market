from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0013_shopsettings_staffprofile"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="fill_amount",
            field=models.DecimalField(
                blank=True,
                decimal_places=3,
                help_text="Optional. How much is inside one stock unit, such as 2 L in 1 pcs.",
                max_digits=12,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="fill_unit",
            field=models.CharField(
                blank=True,
                help_text="Optional. Unit for the fill, such as L or ml.",
                max_length=40,
            ),
        ),
    ]
