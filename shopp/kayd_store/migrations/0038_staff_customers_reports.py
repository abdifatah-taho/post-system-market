from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0037_quotation"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="can_customers",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="can_reports",
            field=models.BooleanField(default=False),
        ),
    ]
