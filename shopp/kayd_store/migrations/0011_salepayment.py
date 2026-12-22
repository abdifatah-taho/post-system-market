from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def backfill_sale_payments(apps, schema_editor):
    Sale = apps.get_model("kayd_store", "Sale")
    SalePayment = apps.get_model("kayd_store", "SalePayment")
    for sale in Sale.objects.all():
        if SalePayment.objects.filter(sale=sale).exists():
            continue
        amount = getattr(sale, "amount_paid", None) or getattr(sale, "total", None)
        if amount and amount > 0 and sale.account_id:
            SalePayment.objects.create(
                sale=sale,
                account_id=sale.account_id,
                amount=amount,
            )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("kayd_store", "0010_shop_complete"),
    ]

    operations = [
        migrations.CreateModel(
            name="SalePayment",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "amount",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=14,
                        validators=[
                            django.core.validators.MinValueValidator(
                                Decimal("0.01"),
                                message="Amount must be greater than zero.",
                            )
                        ],
                    ),
                ),
                (
                    "account",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="sale_payments",
                        to="kayd_store.account",
                    ),
                ),
                (
                    "sale",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="payments",
                        to="kayd_store.sale",
                    ),
                ),
            ],
            options={
                "ordering": ["id"],
            },
        ),
        migrations.AddConstraint(
            model_name="salepayment",
            constraint=models.UniqueConstraint(
                fields=("sale", "account"),
                name="unique_sale_payment_account",
            ),
        ),
        migrations.AddConstraint(
            model_name="salepayment",
            constraint=models.CheckConstraint(
                condition=models.Q(("amount__gt", 0)),
                name="sale_payment_amount_positive",
            ),
        ),
        migrations.RunPython(backfill_sale_payments, noop_reverse),
    ]
