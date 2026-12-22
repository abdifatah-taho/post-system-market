import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0026_stockbatch_purchase"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Shift",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("open", "Open"), ("closed", "Closed")], default="open", max_length=10)),
                ("opened_at", models.DateTimeField()),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("opening_cash", models.DecimalField(decimal_places=2, default=Decimal("0.00"), help_text="Cash counted in the drawer when the shift opened.", max_digits=14, validators=[django.core.validators.MinValueValidator(Decimal("0"))])),
                ("closing_cash", models.DecimalField(blank=True, decimal_places=2, help_text="Cash counted in the drawer when the shift closed.", max_digits=14, null=True, validators=[django.core.validators.MinValueValidator(Decimal("0"))])),
                ("opening_notes", models.TextField(blank=True)),
                ("closing_notes", models.TextField(blank=True)),
                ("closed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="shifts_closed", to=settings.AUTH_USER_MODEL)),
                ("opened_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shifts_opened", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-opened_at", "-id"],
            },
        ),
        migrations.AddField(
            model_name="sale",
            name="shift",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="sales", to="kayd_store.shift"),
        ),
        migrations.AddConstraint(
            model_name="shift",
            constraint=models.UniqueConstraint(condition=models.Q(("status", "open")), fields=("status",), name="unique_open_shift"),
        ),
    ]
