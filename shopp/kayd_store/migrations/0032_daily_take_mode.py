from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0031_customer_daily_pills"),
    ]

    operations = [
        migrations.AddField(
            model_name="customerdailyplan",
            name="take_mode",
            field=models.CharField(
                choices=[("manual", "Manual"), ("auto", "Auto")],
                default="manual",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="customerdailyplan",
            name="auto_since",
            field=models.DateField(blank=True, null=True),
        ),
    ]
