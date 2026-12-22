from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0025_brand_and_size_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockbatch",
            name="purchase",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="lots",
                to="kayd_store.purchase",
            ),
        ),
    ]
