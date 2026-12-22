from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0022_sale_discount"),
    ]

    operations = [
        migrations.AddField(
            model_name="customer",
            name="remind_on",
            field=models.DateField(
                blank=True,
                help_text="On this day, alert if they still owe money.",
                null=True,
            ),
        ),
    ]
