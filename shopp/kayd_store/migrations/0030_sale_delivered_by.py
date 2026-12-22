from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0029_size_carton"),
    ]

    operations = [
        migrations.AddField(
            model_name="sale",
            name="delivered_by",
            field=models.CharField(
                blank=True,
                help_text="Optional. Who took the goods to the customer.",
                max_length=120,
            ),
        ),
    ]
