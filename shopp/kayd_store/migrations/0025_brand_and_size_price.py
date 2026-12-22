from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0024_product_stock_sizes"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="product",
            name="unique_product_name_in_subcategory",
        ),
        migrations.RemoveConstraint(
            model_name="product",
            name="unique_product_name_in_category_no_sub",
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.UniqueConstraint(
                condition=models.Q(("subcategory__isnull", False)),
                fields=("subcategory", "name", "brand"),
                name="unique_product_name_brand_in_subcategory",
            ),
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.UniqueConstraint(
                condition=models.Q(("subcategory__isnull", True)),
                fields=("category", "name", "brand"),
                name="unique_product_name_brand_in_category",
            ),
        ),
        migrations.AddField(
            model_name="productstocksize",
            name="selling_price",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=12,
            ),
        ),
    ]
