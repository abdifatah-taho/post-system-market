from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0018_customer_is_walk"),
    ]

    operations = [
        migrations.AlterField(
            model_name="product",
            name="subcategory",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="products",
                to="kayd_store.subcategory",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="product",
            name="unique_product_name_in_subcategory",
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.UniqueConstraint(
                condition=models.Q(("subcategory__isnull", False)),
                fields=("subcategory", "name"),
                name="unique_product_name_in_subcategory",
            ),
        ),
        migrations.AddConstraint(
            model_name="product",
            constraint=models.UniqueConstraint(
                condition=models.Q(("subcategory__isnull", True)),
                fields=("category", "name"),
                name="unique_product_name_in_category_no_sub",
            ),
        ),
    ]
