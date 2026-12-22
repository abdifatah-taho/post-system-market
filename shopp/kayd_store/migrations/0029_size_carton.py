from decimal import Decimal

from django.db import migrations, models


def copy_single_cartons(apps, schema_editor):
    ProductStockSize = apps.get_model("kayd_store", "ProductStockSize")
    SizeCarton = apps.get_model("kayd_store", "SizeCarton")
    for size in ProductStockSize.objects.all():
        pieces = int(size.pieces_per_carton or 1)
        if pieces < 2:
            continue
        SizeCarton.objects.get_or_create(
            stock_size_id=size.pk,
            pieces=pieces,
            defaults={"price": size.carton_price or Decimal("0.00")},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0028_size_carton"),
    ]

    operations = [
        migrations.CreateModel(
            name="SizeCarton",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("pieces", models.PositiveIntegerField()),
                (
                    "price",
                    models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12),
                ),
                (
                    "stock_size",
                    models.ForeignKey(
                        on_delete=models.deletion.CASCADE,
                        related_name="cartons",
                        to="kayd_store.productstocksize",
                    ),
                ),
            ],
            options={"ordering": ["pieces", "id"]},
        ),
        migrations.AddConstraint(
            model_name="sizecarton",
            constraint=models.UniqueConstraint(
                fields=("stock_size", "pieces"),
                name="unique_size_carton_pieces",
            ),
        ),
        migrations.AddField(
            model_name="stockbatch",
            name="pack_size",
            field=models.PositiveIntegerField(
                blank=True,
                help_text="Pieces inside the carton on this receipt. Stock is still counted in pieces.",
                null=True,
            ),
        ),
        migrations.RunPython(copy_single_cartons, migrations.RunPython.noop),
    ]
