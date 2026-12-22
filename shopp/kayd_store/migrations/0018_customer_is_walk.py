from django.db import migrations, models


def mark_walk_customers(apps, schema_editor):
    Customer = apps.get_model("kayd_store", "Customer")
    Customer.objects.filter(notes__icontains="Walk customer").update(is_walk=True)


def unmark_walk_customers(apps, schema_editor):
    Customer = apps.get_model("kayd_store", "Customer")
    Customer.objects.filter(is_walk=True).update(is_walk=False)


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0017_purchase_sell_price"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="is_walk",
            field=models.BooleanField(
                default=False,
                help_text="Walk customer (name + phone). Untick for account / credit customers.",
            ),
        ),
        migrations.RunPython(mark_walk_customers, unmark_walk_customers),
    ]
