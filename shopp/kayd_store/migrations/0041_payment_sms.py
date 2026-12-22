from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("kayd_store", "0040_sizecarton_buy_cost"),
    ]

    operations = [
        migrations.CreateModel(
            name="PaymentSms",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("raw_text", models.TextField()),
                ("fingerprint", models.CharField(max_length=64, unique=True)),
                ("service", models.CharField(choices=[("zaad", "Zaad"), ("edahab", "eDahab")], max_length=12)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=14)),
                ("sender_phone", models.CharField(blank=True, max_length=40)),
                ("reference", models.CharField(blank=True, max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="payment_messages", to="kayd_store.account")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="payment_messages", to=settings.AUTH_USER_MODEL)),
                ("customer_payment", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="payment_messages", to="kayd_store.customerpayment")),
                ("sale", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="payment_messages", to="kayd_store.sale")),
            ],
            options={
                "ordering": ["-created_at", "-id"],
            },
        ),
    ]
