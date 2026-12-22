from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone


def trim(value):
    text = format(Decimal(value).normalize(), "f")
    if text in {"-0", "-0.0"}:
        return "0"
    return text


def money(value):
    """Every shop amount is US dollars."""
    return Decimal(value or 0).quantize(Decimal("0.01"))


def shillings_text(value):
    amount = Decimal(value or 0).quantize(Decimal("0.01"))
    whole = amount.to_integral_value()
    if amount == whole:
        return f"{int(whole):,}"
    return f"{amount:,.2f}"


SHOP_ACCOUNTS = ("Saad", "eDahab", "Cash")


class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def clean(self):
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValidationError({"name": "Name is required."})
        taken = Category.objects.filter(name__iexact=self.name)
        if self.pk:
            taken = taken.exclude(pk=self.pk)
        if taken.exists():
            raise ValidationError({"name": "This category already exists."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Subcategory(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="subcategories",
    )
    name = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__name", "name"]
        verbose_name_plural = "subcategories"
        constraints = [
            models.UniqueConstraint(
                fields=["category", "name"],
                name="unique_subcategory_name",
            )
        ]

    def __str__(self):
        return f"{self.category.name} — {self.name}"

    def clean(self):
        self.name = (self.name or "").strip()
        errors = {}
        if not self.name:
            errors["name"] = "Name is required."
        if self.name and self.category_id:
            taken = Subcategory.objects.filter(
                category_id=self.category_id,
                name__iexact=self.name,
            )
            if self.pk:
                taken = taken.exclude(pk=self.pk)
            if taken.exists():
                errors["name"] = "This subcategory already exists in the category."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Product(models.Model):
    """Item definition. Stock quantity and expiry are recorded later, on inventory."""

    name = models.CharField(max_length=180)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    subcategory = models.ForeignKey(
        Subcategory,
        on_delete=models.PROTECT,
        related_name="products",
        null=True,
        blank=True,
    )
    brand = models.CharField(max_length=120, blank=True)
    size_variant = models.CharField(
        max_length=80,
        blank=True,
        help_text="Physical size of this item when it is a different product, such as 5L or 2L.",
    )
    buy_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Cost of one buy unit, such as $50 for one bag. Each stock purchase keeps its own cost.",
    )
    low_stock_min = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Alert when buy units on hand fall below this number, such as 5 bags.",
    )
    stock_unit = models.CharField(
        max_length=40,
        help_text="The unit stock is counted in, such as kg, pcs, L, ml, or liter.",
    )
    package_unit = models.CharField(
        max_length=40,
        help_text="The package name, such as Bag, Carton, or Bottle.",
    )
    package_content = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Package content must be greater than zero.",
            )
        ],
        help_text="How many stock units are inside one package.",
    )
    fill_amount = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Fill amount must be greater than zero.",
            )
        ],
        help_text="Optional. How much is inside one stock unit, such as 2 L in 1 pcs.",
    )
    fill_unit = models.CharField(
        max_length=40,
        blank=True,
        help_text="Optional. Unit for the fill, such as L or ml.",
    )
    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Current cost of one stock unit, in dollars. Set when you buy stock.",
    )
    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Current selling price of one stock unit, in dollars. Set when you buy stock.",
    )
    stock_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["subcategory", "name", "brand"],
                condition=models.Q(subcategory__isnull=False),
                name="unique_product_name_brand_in_subcategory",
            ),
            models.UniqueConstraint(
                fields=["category", "name", "brand"],
                condition=models.Q(subcategory__isnull=True),
                name="unique_product_name_brand_in_category",
            ),
            models.CheckConstraint(
                condition=models.Q(package_content__gt=0),
                name="product_package_content_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_price__gte=0),
                name="product_cost_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(selling_price__gte=0),
                name="product_selling_price_nonnegative",
            ),
        ]

    def __str__(self):
        return self.name

    def package_equation(self):
        base = f"1 {self.package_unit} = {trim(self.package_content)} {self.stock_unit}"
        if self.fill_amount and self.fill_unit:
            return (
                f"{base} · 1 {self.stock_unit} = "
                f"{trim(self.fill_amount)} {self.fill_unit}"
            )
        return base

    def unit_choices(self):
        choices = [self.stock_unit]
        if self.package_unit != self.stock_unit:
            choices.append(self.package_unit)
        return choices

    def cost_for_unit(self, unit):
        if unit == self.package_unit and unit != self.stock_unit:
            return money(self.cost_price * self.package_content)
        return money(self.cost_price)

    def sell_units_label(self):
        parts = []
        for unit in self.sale_units.all():
            label = f"{trim(unit.quantity)} {self.stock_unit}"
            if unit.selling_price:
                label += f" ${trim(unit.selling_price)}"
            parts.append(label)
        return ", ".join(parts)

    def buy_units_on_hand(self):
        if not self.package_content:
            return Decimal("0")
        return (Decimal(self.stock_on_hand) / Decimal(self.package_content)).quantize(
            Decimal("0.001")
        )

    def is_low_stock(self):
        if self.low_stock_min is None:
            return False
        return self.buy_units_on_hand() < Decimal(self.low_stock_min)

    def stock_label(self):
        return f"{trim(self.stock_on_hand)} {self.stock_unit}"

    def clean(self):
        self.name = (self.name or "").strip()
        self.brand = (self.brand or "").strip()
        self.size_variant = (self.size_variant or "").strip()
        self.stock_unit = (self.stock_unit or "").strip()
        self.package_unit = (self.package_unit or "").strip()
        self.fill_unit = (self.fill_unit or "").strip()
        errors = {}
        if not self.name:
            errors["name"] = "Name is required."
        if not self.stock_unit:
            errors["stock_unit"] = "Stock unit is required."
        if not self.package_unit:
            errors["package_unit"] = "Package unit is required."
        has_fill_amount = self.fill_amount is not None
        has_fill_unit = bool(self.fill_unit)
        if has_fill_amount and not has_fill_unit:
            errors["fill_unit"] = "Enter the unit for what is inside each piece (L, ml…)."
        if has_fill_unit and not has_fill_amount:
            errors["fill_amount"] = "Enter how much is inside each piece."
        if has_fill_amount and self.fill_amount is not None and self.fill_amount <= 0:
            errors["fill_amount"] = "Fill amount must be greater than zero."
        if (
            self.subcategory_id
            and self.category_id
            and self.subcategory.category_id != self.category_id
        ):
            errors["subcategory"] = "Choose a subcategory from the selected category."
        if self.name and "subcategory" not in errors:
            brand = self.brand or ""
            if self.subcategory_id:
                taken = Product.objects.filter(
                    subcategory_id=self.subcategory_id,
                    name__iexact=self.name,
                    brand__iexact=brand,
                )
            else:
                taken = Product.objects.filter(
                    category_id=self.category_id,
                    subcategory__isnull=True,
                    name__iexact=self.name,
                    brand__iexact=brand,
                )
            dup_msg = "This product and brand already exist."
            if self.pk:
                taken = taken.exclude(pk=self.pk)
            if taken.exists():
                errors["name"] = dup_msg
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class ProductSaleUnit(models.Model):
    """A quantity this product can be sold in, such as 25 kg or 12.5 kg."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="sale_units",
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Sell quantity must be greater than zero.",
            )
        ],
    )
    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Price for this sell size. It is never calculated from another size.",
    )

    class Meta:
        ordering = ["-quantity", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "quantity"],
                name="unique_product_sale_quantity",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="product_sale_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(selling_price__gte=0),
                name="product_sale_price_nonnegative",
            ),
        ]

    def __str__(self):
        price = f" ${trim(self.selling_price)}" if self.selling_price else ""
        return f"{trim(self.quantity)} {self.product.stock_unit}{price}"

    def price_for_form(self):
        """The price shown when restocking. A blank size price uses the product sell price."""
        if self.selling_price:
            return self.selling_price
        return money(self.quantity * (self.product.selling_price or 0))


class ProductStockSize(models.Model):
    """A physical size this one product can be bought in, such as 2L or 5L."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="stock_sizes",
    )
    label = models.CharField(max_length=40)
    stock_on_hand = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0"),
    )
    selling_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Price of one bottle or piece of this size.",
    )
    pieces_per_carton = models.PositiveIntegerField(
        default=1,
        help_text="How many bottles are in one carton of this size. 1 means you sell the piece only.",
    )
    carton_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Price of one full carton of this size. It is its own price.",
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "label"],
                name="unique_product_stock_size",
            )
        ]

    def __str__(self):
        return f"{self.label} ({trim(self.stock_on_hand)})"

    @property
    def full_cartons(self):
        per = self.display_piece_count()
        if per <= 1:
            return 0
        return int(Decimal(self.stock_on_hand) // Decimal(per))

    @property
    def loose_bottles(self):
        per = self.display_piece_count()
        if per <= 1:
            return Decimal(self.stock_on_hand)
        return Decimal(self.stock_on_hand) - (Decimal(self.full_cartons) * Decimal(per))

    def clean(self):
        self.label = (self.label or "").strip()
        if not self.pieces_per_carton or self.pieces_per_carton < 1:
            raise ValidationError({"pieces_per_carton": "A carton needs at least 1 bottle."})
        if not self.label:
            raise ValidationError({"label": "Size is required."})
        if self.product_id:
            taken = ProductStockSize.objects.filter(
                product_id=self.product_id,
                label__iexact=self.label,
            )
            if self.pk:
                taken = taken.exclude(pk=self.pk)
            if taken.exists():
                raise ValidationError({"label": "This size is already on the product."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def display_piece_count(self):
        """Pieces in the only carton. Zero when this size has several cartons."""
        cartons = list(self.cartons.all())
        if len(cartons) == 1:
            return int(cartons[0].pieces)
        if not cartons:
            return int(self.pieces_per_carton or 1)
        return 0


class SizeCarton(models.Model):
    """One way to buy a size, such as a carton of 5 or a carton of 10."""

    stock_size = models.ForeignKey(
        ProductStockSize,
        on_delete=models.CASCADE,
        related_name="cartons",
    )
    pieces = models.PositiveIntegerField()
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    buy_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="What you paid for one carton of this size.",
    )

    class Meta:
        ordering = ["pieces", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["stock_size", "pieces"],
                name="unique_size_carton_pieces",
            )
        ]

    def __str__(self):
        return f"{self.stock_size.label} · {self.pieces}"

    def clean(self):
        if not self.pieces or self.pieces < 2:
            raise ValidationError({"pieces": "A carton holds at least 2 pieces."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class StockBatch(models.Model):
    """One purchase of one product. A new buy is always a new row."""

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="batches",
    )
    stock_size = models.ForeignKey(
        "ProductStockSize",
        on_delete=models.PROTECT,
        related_name="batches",
        null=True,
        blank=True,
    )
    pack_size = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Pieces inside the carton on this receipt. Stock is still counted in pieces.",
    )
    supplier = models.ForeignKey(
        "Supplier",
        on_delete=models.PROTECT,
        related_name="batches",
    )
    purchase = models.ForeignKey(
        "Purchase",
        on_delete=models.PROTECT,
        related_name="lots",
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
        help_text="How many buy units were purchased.",
    )
    cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Cost of one buy unit on this purchase.",
    )
    purchased_on = models.DateField(default=date.today)
    expiry_date = models.DateField(null=True, blank=True)
    alert_days = models.PositiveIntegerField(
        default=30,
        help_text="Warn this many days before this batch expires.",
    )
    quantity_left = models.DecimalField(
        max_digits=14,
        decimal_places=3,
        default=Decimal("0"),
        help_text="Content units still in this batch.",
    )
    receipt = models.FileField(upload_to="stock_batches/%Y/%m/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["expiry_date", "purchased_on", "id"]

    def __str__(self):
        return f"{self.product} · {trim(self.quantity)} · {self.purchased_on}"

    @property
    def line_total(self):
        return money(Decimal(self.quantity) * Decimal(self.cost))

    def content_units(self):
        return (Decimal(self.quantity) * Decimal(self.product.package_content)).quantize(
            Decimal("0.001")
        )

    def days_to_expiry(self):
        if not self.expiry_date:
            return None
        return (self.expiry_date - date.today()).days

    def expiry_alert(self):
        days = self.days_to_expiry()
        if days is None or self.quantity_left <= 0:
            return False
        return days <= self.alert_days

    def clean(self):
        if self.expiry_date and self.purchased_on and self.expiry_date < self.purchased_on:
            raise ValidationError({"expiry_date": "Expiry cannot be before the purchase date."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Supplier(models.Model):
    name = models.CharField(max_length=180, unique=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="What you already owed this supplier before Kayd Store (from your old book).",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        self.name = (self.name or "").strip()
        self.phone = (self.phone or "").strip()
        self.address = (self.address or "").strip()
        self.notes = (self.notes or "").strip()
        if not self.name:
            raise ValidationError({"name": "Name is required."})
        if self.opening_balance is None:
            self.opening_balance = money(0)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def _records(self, relation_name):
        try:
            return getattr(self, relation_name)
        except AttributeError:
            return None

    def _total(self, relation_name, field):
        records = self._records(relation_name)
        if records is None:
            return money(0)
        total = records.aggregate(total=Sum(field))["total"]
        return money(total)

    @property
    def batch_total(self):
        total = self.batches.filter(purchase__isnull=True).aggregate(
            total=Sum(
                ExpressionWrapper(
                    F("quantity") * F("cost"),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                )
            )
        )["total"]
        return money(total)

    @property
    def total_purchases(self):
        return money(self._total("purchases", "total") + self.batch_total)

    @property
    def total_paid(self):
        return self._total("payments", "amount")

    @property
    def current_balance(self):
        return money(money(self.opening_balance) + self.total_purchases - self.total_paid)

    @property
    def last_purchase(self):
        records = self._records("purchases")
        if records is None:
            return None
        return records.order_by("-purchase_date", "-id").first()

    @property
    def last_payment(self):
        records = self._records("payments")
        if records is None:
            return None
        return records.order_by("-payment_date", "-id").first()

    @property
    def purchase_history(self):
        records = self._records("purchases")
        if records is None:
            return []
        return records.all()

    @property
    def payment_history(self):
        records = self._records("payments")
        if records is None:
            return []
        return records.all()

    def ledger(self):
        """Purchases add what is owed. Payments reduce it. Balance is kept after each row."""
        events = []
        opening = money(self.opening_balance)
        if opening:
            opened = timezone.localtime(self.created_at).date() if self.created_at else date.today()
            events.append(
                {
                    "date": opened,
                    "sort": (date.min, -1, 0),
                    "kind": "Opening",
                    "detail": "Opening balance",
                    "linked": None,
                    "amount": opening,
                    "amount_paid": money(0),
                    "method": "",
                    "file": None,
                    "sign": 1,
                }
            )
        for purchase in self.purchases.all():
            events.append(
                {
                    "date": purchase.purchase_date,
                    "sort": (purchase.purchase_date, 0, purchase.pk),
                    "kind": "Purchase",
                    "detail": f"Purchase #{purchase.pk}",
                    "linked": purchase,
                    "amount": money(purchase.total),
                    "amount_paid": money(purchase.amount_paid),
                    "method": "",
                    "file": None,
                    "sign": 1,
                }
            )
        for batch in self.batches.select_related("product").filter(purchase__isnull=True):
            paid = money(
                batch.payments.aggregate(total=Sum("amount"))["total"]
                if hasattr(batch, "payments")
                else 0
            )
            method = ""
            first_pay = batch.payments.select_related("account").order_by("id").first() if hasattr(batch, "payments") else None
            if first_pay:
                method = first_pay.account.name
            events.append(
                {
                    "date": batch.purchased_on,
                    "sort": (batch.purchased_on, 0, batch.pk),
                    "kind": "Purchase",
                    "detail": f"{batch.product.name} · {trim(batch.quantity)} {batch.product.package_unit}",
                    "linked": batch,
                    "amount": batch.line_total,
                    "amount_paid": paid,
                    "method": method,
                    "file": batch.receipt if batch.receipt else None,
                    "sign": 1,
                }
            )
        for payment in self.payments.select_related("account"):
            events.append(
                {
                    "date": payment.payment_date,
                    "sort": (payment.payment_date, 1, payment.pk),
                    "kind": "Payment",
                    "detail": payment.notes or "Payment",
                    "linked": payment,
                    "amount": money(payment.amount),
                    "amount_paid": money(payment.amount),
                    "method": payment.account.name,
                    "file": None,
                    "sign": -1,
                }
            )
        events.sort(key=lambda row: row["sort"])
        balance = money(0)
        for row in events:
            balance = money(balance + (row["amount"] * row["sign"]))
            row["balance_after"] = balance
        return events


class SupplierProduct(models.Model):
    """Which products a supplier can bring. Editable at any time."""

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.CASCADE,
        related_name="product_links",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="supplier_links",
    )

    class Meta:
        ordering = ["product__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "product"],
                name="unique_supplier_product",
            )
        ]

    def __str__(self):
        return f"{self.supplier.name} · {self.product.name}"


class Account(models.Model):
    """Saad, eDahab, and Cash. Opening balance is money already in the till."""

    name = models.CharField(max_length=180, unique=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        self.name = (self.name or "").strip()
        self.phone = (self.phone or "").strip()
        self.address = (self.address or "").strip()
        self.notes = (self.notes or "").strip()
        if not self.name:
            raise ValidationError({"name": "Name is required."})
        if self.name not in SHOP_ACCOUNTS:
            raise ValidationError(
                {"name": "The only accounts are Saad, eDahab, and Cash."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def total_paid(self):
        total = self.payments.aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def total_expenses(self):
        total = self.expenses.aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def last_payment(self):
        return self.payments.order_by("-payment_date", "-id").first()

    @property
    def payment_history(self):
        return self.payments.all()

    @property
    def expense_history(self):
        return self.expenses.all()

    @property
    def total_received(self):
        sales = self.sale_payments.aggregate(total=Sum("amount"))["total"]
        customer = self.customer_payments.aggregate(total=Sum("amount"))["total"]
        return money(sales) + money(customer)

    @property
    def pill_deposits(self):
        total = self.daily_entries.filter(kind="deposit").aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def pill_takes(self):
        total = self.daily_entries.filter(kind="take").aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def loans_given(self):
        total = self.customer_loans.aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def balance(self):
        return money(
            self.opening_balance
            + self.total_received
            + self.pill_deposits
            - self.total_paid
            - self.total_expenses
            - self.pill_takes
            - self.loans_given
        )

    @property
    def sale_history(self):
        return Sale.objects.filter(payments__account=self).distinct()


class Customer(models.Model):
    name = models.CharField(max_length=180)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    is_walk = models.BooleanField(
        default=False,
        help_text="Walk customer (name + phone). Untick for account / credit customers.",
    )
    opening_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="What this customer already owed before Kayd Store (from your old book).",
    )
    remind_on = models.DateField(
        null=True,
        blank=True,
        help_text="On this day, alert if they still owe money.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def clean(self):
        self.name = (self.name or "").strip()
        self.phone = (self.phone or "").strip()
        self.address = (self.address or "").strip()
        self.notes = (self.notes or "").strip()
        if not self.name:
            raise ValidationError({"name": "Name is required."})
        if self.opening_balance is None:
            self.opening_balance = money(0)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def total_sales(self):
        total = self.sales.aggregate(total=Sum("total"))["total"]
        return money(total)

    @property
    def total_paid(self):
        sales_paid = self.sales.aggregate(total=Sum("amount_paid"))["total"]
        extras = self.payments.aggregate(total=Sum("amount"))["total"]
        return money(sales_paid) + money(extras)

    @property
    def total_borrowed(self):
        total = self.loans.aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def current_balance(self):
        return money(
            self.opening_balance + self.total_sales + self.total_borrowed - self.total_paid
        )

    def daily_amount(self):
        plan = CustomerDailyPlan.objects.filter(customer=self).first()
        return money(plan.daily_amount) if plan else money("3.00")

    def daily_shillings(self):
        plan = CustomerDailyPlan.objects.filter(customer=self).first()
        if plan is None:
            return money(0)
        return money(plan.daily_shillings)

    def pill_deposited(self):
        total = self.daily_entries.filter(kind=CustomerDailyEntry.DEPOSIT).aggregate(
            total=Sum("amount")
        )["total"]
        return money(total)

    def pill_taken(self):
        total = self.daily_entries.filter(kind=CustomerDailyEntry.TAKE).aggregate(
            total=Sum("amount")
        )["total"]
        return money(total)

    def pill_balance(self):
        return money(self.pill_deposited() - self.pill_taken())


class Purchase(models.Model):
    """An order from a supplier. Stock and payment change only when goods are received."""

    ORDERED = "ordered"
    PARTIALLY_RECEIVED = "partial"
    RECEIVED = "received"
    STATUS_CHOICES = [
        (ORDERED, "Ordered"),
        (PARTIALLY_RECEIVED, "Partially received"),
        (RECEIVED, "Received"),
    ]

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="purchases",
        null=True,
        blank=True,
    )
    purchase_date = models.DateField(default=date.today)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=ORDERED)
    notes = models.TextField(blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-purchase_date", "-id"]

    def __str__(self):
        supplier = self.supplier.name if self.supplier_id else "Purchase"
        return f"{supplier} {self.purchase_date}"

    def clean(self):
        self.notes = (self.notes or "").strip()
        if self.status not in dict(self.STATUS_CHOICES):
            raise ValidationError({"status": "Choose a purchase status."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def amount_paid(self):
        total = self.payments.aggregate(total=Sum("amount"))["total"]
        return money(total)

    @property
    def balance(self):
        return money(self.total - self.amount_paid)

    def refresh_total(self):
        total = self.items.aggregate(total=Sum("line_total"))["total"]
        self.total = money(total)
        self.save(update_fields=["total", "updated_at"])

    def refresh_status(self):
        items = list(self.items.all())
        if items and all(item.received_quantity >= item.quantity for item in items):
            self.status = self.RECEIVED
        elif any(item.received_quantity > 0 for item in items):
            self.status = self.PARTIALLY_RECEIVED
        else:
            self.status = self.ORDERED
        self.save(update_fields=["status", "updated_at"])


class PurchaseItem(models.Model):
    """One product line. The unit and dollar cost stay as they were on this order."""

    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="purchase_items",
    )
    stock_size = models.ForeignKey(
        "ProductStockSize",
        on_delete=models.PROTECT,
        related_name="purchase_lines",
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Quantity must be greater than zero.",
            )
        ],
    )
    unit = models.CharField(max_length=40)
    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Dollars for one of the chosen unit. This price stays on the purchase.",
    )
    sell_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Selling dollars for one stock unit. Applied to the product when goods are received.",
    )
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    stock_unit = models.CharField(max_length=40)
    package_unit = models.CharField(max_length=40)
    package_content = models.DecimalField(max_digits=12, decimal_places=3)
    received_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        default=Decimal("0"),
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="purchase_item_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_cost__gte=0),
                name="purchase_item_unit_cost_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(sell_price__gte=0),
                name="purchase_item_sell_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(received_quantity__gte=0),
                name="purchase_item_received_nonnegative",
            ),
        ]

    def __str__(self):
        return f"{trim(self.quantity)} {self.unit} {self.product.name}"

    def cost_per_stock_unit(self):
        """Convert line unit cost into dollars per stock unit for the product."""
        if self.unit == self.package_unit and self.unit != self.stock_unit:
            per = self._buy_piece_count() or self.package_content
            if per:
                return money(Decimal(self.unit_cost) / Decimal(per))
        return money(self.unit_cost)

    def _buy_piece_count(self):
        pieces = getattr(self, "_receive_pieces", None)
        if pieces:
            return Decimal(pieces)
        if not self.stock_size_id:
            return None
        cartons = list(self.stock_size.cartons.all())
        if len(cartons) == 1:
            return Decimal(cartons[0].pieces)
        if not cartons and self.stock_size.pieces_per_carton > 1:
            return Decimal(self.stock_size.pieces_per_carton)
        return None

    def display_cost(self):
        if self.unit_cost:
            return self.unit_cost
        if self.product_id:
            return self.product.cost_for_unit(self.unit)
        return money(0)

    def display_sell(self):
        if self.sell_price:
            return self.sell_price
        if self.product_id:
            return self.product.selling_price
        return money(0)

    def apply_prices_to_product(self, update_cost=True, update_sell=True):
        """Push this line's cost and sell price onto the product for POS."""
        product = Product.objects.get(pk=self.product_id)
        fields = ["updated_at"]
        if update_cost:
            product.cost_price = self.cost_per_stock_unit()
            fields.append("cost_price")
            if self.unit == self.package_unit:
                product.buy_cost = money(self.unit_cost)
            elif self.package_content:
                product.buy_cost = money(Decimal(self.unit_cost) * Decimal(self.package_content))
            fields.append("buy_cost")
        if update_sell:
            product.selling_price = money(self.sell_price)
            fields.append("selling_price")
        if len(fields) > 1:
            product.save(update_fields=fields)
        return product

    def clean(self):
        self.unit = (self.unit or "").strip()
        if self.product_id:
            if not self.stock_unit:
                self.stock_unit = self.product.stock_unit
            if not self.package_unit:
                self.package_unit = self.product.package_unit
            if not self.package_content:
                self.package_content = self.product.package_content
            if self.unit not in self.product.unit_choices():
                raise ValidationError(
                    {"unit": "Choose the stock unit or the package unit for this product."}
                )
        if self.received_quantity is None:
            self.received_quantity = Decimal("0")
        if self.sell_price is None:
            self.sell_price = money(0)
        if self.quantity is not None and self.received_quantity > self.quantity:
            raise ValidationError(
                {"received_quantity": "Received quantity cannot be more than ordered."}
            )
        if self.quantity is not None and self.unit_cost is not None:
            self.line_total = money(self.quantity * self.unit_cost)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def remaining(self):
        return self.quantity - self.received_quantity

    def to_stock_units(self, quantity):
        if self.unit == self.package_unit and self.unit != self.stock_unit:
            per = self._buy_piece_count() or self.package_content
            return Decimal(quantity) * Decimal(per)
        return Decimal(quantity)

    def received_stock_label(self):
        return f"{trim(self.to_stock_units(self.received_quantity))} {self.stock_unit}"


class Payment(models.Model):
    """Dollars paid from a shop account when goods are received."""

    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
    )
    stock_batch = models.ForeignKey(
        StockBatch,
        on_delete=models.PROTECT,
        related_name="payments",
        null=True,
        blank=True,
    )
    payment_date = models.DateField(default=date.today)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.01"),
                message="Amount must be greater than zero.",
            )
        ],
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="payment_amount_positive",
            ),
        ]

    def __str__(self):
        return f"{self.account.name} ${self.amount}"

    def save(self, *args, **kwargs):
        self.notes = (self.notes or "").strip()
        self.full_clean()
        super().save(*args, **kwargs)


class SupplierReceipt(models.Model):
    """A photo or PDF of the supplier's paper receipt, for a payment or received goods."""

    PAYMENT = "payment"
    STOCK = "stock"
    KIND_CHOICES = [
        (PAYMENT, "Money I paid"),
        (STOCK, "Goods on hand"),
    ]

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.CASCADE,
        related_name="receipts",
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    payment = models.ForeignKey(
        Payment,
        on_delete=models.CASCADE,
        related_name="receipts",
        null=True,
        blank=True,
    )
    purchase = models.ForeignKey(
        Purchase,
        on_delete=models.CASCADE,
        related_name="receipts",
        null=True,
        blank=True,
    )
    file = models.FileField(upload_to="supplier_receipts/%Y/%m/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(kind="payment", payment__isnull=False, purchase__isnull=True)
                    | models.Q(kind="stock", purchase__isnull=False, payment__isnull=True)
                ),
                name="supplier_receipt_one_target",
            ),
        ]

    def __str__(self):
        return f"{self.supplier} {self.get_kind_display()}"

    def clean(self):
        if self.kind == self.PAYMENT:
            self.purchase = None
            if not self.payment_id:
                raise ValidationError({"payment": "Choose the payment this receipt belongs to."})
            if self.payment.supplier_id != self.supplier_id:
                raise ValidationError({"payment": "Choose a payment for this supplier."})
        elif self.kind == self.STOCK:
            self.payment = None
            if not self.purchase_id:
                raise ValidationError({"purchase": "Choose the received goods this receipt belongs to."})
            if self.purchase.supplier_id != self.supplier_id:
                raise ValidationError({"purchase": "Choose goods bought from this supplier."})
            received = self.purchase.items.filter(received_quantity__gt=0).exists()
            if not received:
                raise ValidationError(
                    {"purchase": "Receive the goods onto stock before uploading this receipt."}
                )
        else:
            raise ValidationError({"kind": "Choose money paid or goods on hand."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Shift(models.Model):
    """One working session. Cash in the drawer is counted when it opens and when it closes."""

    OPEN = "open"
    CLOSED = "closed"
    STATUS_CHOICES = [
        (OPEN, "Open"),
        (CLOSED, "Closed"),
    ]

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=OPEN)
    opened_at = models.DateTimeField(default=timezone.now)
    closed_at = models.DateTimeField(null=True, blank=True)
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="shifts_opened",
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="shifts_closed",
        null=True,
        blank=True,
    )
    opening_cash = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Cash counted in the drawer when the shift opened.",
    )
    closing_cash = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Cash counted in the drawer when the shift closed.",
    )
    opening_notes = models.TextField(blank=True)
    closing_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-opened_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["status"],
                condition=models.Q(status="open"),
                name="unique_open_shift",
            ),
        ]

    def __str__(self):
        return f"Shift {self.opened_at:%Y-%m-%d %H:%M}"

    def clean(self):
        self.opening_notes = (self.opening_notes or "").strip()
        self.closing_notes = (self.closing_notes or "").strip()
        if self.status == self.CLOSED and self.closing_cash is None:
            raise ValidationError({"closing_cash": "Count the cash in the drawer."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def drawer(self):
        """Cash that should be in the drawer, from this shift's sales and cash movements."""
        end = self.closed_at or timezone.now()
        sales_total = money(self.sales.aggregate(total=Sum("total"))["total"])
        tills = []
        cash_sales = money(0)
        for name in SHOP_ACCOUNTS:
            amount = money(
                SalePayment.objects.filter(sale__shift=self, account__name=name).aggregate(
                    total=Sum("amount")
                )["total"]
            )
            tills.append({"name": name, "amount": amount})
            if name == "Cash":
                cash_sales = amount
        span = {"created_at__gte": self.opened_at, "created_at__lte": end}
        customer_cash = money(
            CustomerPayment.objects.filter(account__name="Cash", **span).aggregate(
                total=Sum("amount")
            )["total"]
        )
        pill_cash_in = money(
            CustomerDailyEntry.objects.filter(
                kind=CustomerDailyEntry.DEPOSIT, account__name="Cash", **span
            ).aggregate(total=Sum("amount"))["total"]
        )
        pill_cash_out = money(
            CustomerDailyEntry.objects.filter(
                kind=CustomerDailyEntry.TAKE, account__name="Cash", **span
            ).aggregate(total=Sum("amount"))["total"]
        )
        supplier_cash = money(
            Payment.objects.filter(account__name="Cash", **span).aggregate(total=Sum("amount"))[
                "total"
            ]
        )
        expense_cash = money(
            Expense.objects.filter(account__name="Cash", **span).aggregate(total=Sum("amount"))[
                "total"
            ]
        )
        loan_cash = money(
            CustomerLoan.objects.filter(account__name="Cash", **span).aggregate(total=Sum("amount"))[
                "total"
            ]
        )
        expected = money(
            Decimal(self.opening_cash)
            + cash_sales
            + customer_cash
            + pill_cash_in
            - supplier_cash
            - expense_cash
            - pill_cash_out
            - loan_cash
        )
        difference = None
        if self.closing_cash is not None:
            difference = money(Decimal(self.closing_cash) - expected)
        return {
            "sales_total": sales_total,
            "sales_count": self.sales.count(),
            "tills": tills,
            "customer_cash": customer_cash,
            "pill_cash_in": pill_cash_in,
            "pill_cash_out": pill_cash_out,
            "supplier_cash": supplier_cash,
            "expense_cash": expense_cash,
            "loan_cash": loan_cash,
            "expected": expected,
            "difference": difference,
        }


class Sale(models.Model):
    """A sale takes stock down. Paid dollars go into a shop account; the rest is credit."""

    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="sales",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="sales",
        null=True,
        blank=True,
    )
    shift = models.ForeignKey(
        Shift,
        on_delete=models.PROTECT,
        related_name="sales",
        null=True,
        blank=True,
    )
    sale_date = models.DateField(default=date.today)
    delivered_by = models.CharField(
        max_length=120,
        blank=True,
        help_text="Optional. Who took the goods to the customer.",
    )
    notes = models.TextField(blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    discount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    amount_paid = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-sale_date", "-id"]

    def __str__(self):
        who = self.customer.name if self.customer_id else self.account.name
        return f"{who} {self.sale_date}"

    @property
    def due(self):
        return money(self.total - self.amount_paid)

    @property
    def payment_label(self):
        """How this sale was paid: Cash, Saad, eDahab, Credit, or a mix."""
        parts = []
        for row in self.payments.select_related("account"):
            if row.amount and row.amount > 0:
                parts.append(f"{row.account.name} ${trim(row.amount)}")
        if self.due > 0:
            if self.amount_paid <= 0:
                parts.append("Credit")
            else:
                parts.append(f"Credit ${trim(self.due)}")
        if parts:
            return " · ".join(parts)
        return self.account.name if self.account_id else ""

    def clean(self):
        self.notes = (self.notes or "").strip()
        self.delivered_by = (self.delivered_by or "").strip()
        if self.account_id and self.account.name not in SHOP_ACCOUNTS:
            raise ValidationError({"account": "Choose Saad, eDahab, or Cash."})
        if self.discount is not None and self.discount < 0:
            raise ValidationError({"discount": "Discount cannot be negative."})
        if self.amount_paid is not None and self.total is not None:
            if self.amount_paid < 0:
                raise ValidationError({"amount_paid": "Paid cannot be negative."})
            if self.amount_paid > self.total:
                raise ValidationError({"amount_paid": "Paid cannot be more than the total."})
            if self.amount_paid < self.total and not self.customer_id:
                raise ValidationError(
                    {"customer": "Choose a customer when the sale is not paid in full."}
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def subtotal(self):
        return money(self.total + (self.discount or 0))

    def refresh_total(self):
        gross = money(self.items.aggregate(total=Sum("line_total"))["total"])
        discount = money(self.discount or 0)
        if discount > gross:
            discount = gross
            self.discount = discount
        self.total = money(gross - discount)
        paid = self.payments.aggregate(total=Sum("amount"))["total"]
        self.amount_paid = money(paid)
        if self.amount_paid > self.total:
            self.amount_paid = self.total
        self.save(update_fields=["total", "discount", "amount_paid", "updated_at"])


class SalePayment(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="payments")
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="sale_payments"
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["sale", "account"], name="unique_sale_payment_account"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="sale_payment_amount_positive"
            ),
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class PaymentSms(models.Model):
    """A Zaad or eDahab receipt SMS from the shop phone, used once."""

    ZAAD = "zaad"
    EDAHAB = "edahab"
    SERVICE_CHOICES = [(ZAAD, "Zaad"), (EDAHAB, "eDahab")]

    raw_text = models.TextField()
    fingerprint = models.CharField(max_length=64, unique=True)
    service = models.CharField(max_length=12, choices=SERVICE_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    sender_phone = models.CharField(max_length=40, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="payment_messages"
    )
    sale = models.ForeignKey(
        Sale, on_delete=models.CASCADE, related_name="payment_messages", null=True, blank=True
    )
    customer_payment = models.ForeignKey(
        "CustomerPayment",
        on_delete=models.CASCADE,
        related_name="payment_messages",
        null=True,
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="payment_messages",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.get_service_display()} ${self.amount}"

    def clean(self):
        self.raw_text = (self.raw_text or "").strip()
        self.sender_phone = (self.sender_phone or "").strip()
        self.reference = (self.reference or "").strip()
        if not self.raw_text:
            raise ValidationError({"raw_text": "The SMS text is empty."})
        if self.account_id and self.account.name not in ("Saad", "eDahab"):
            raise ValidationError({"account": "SMS payments go to Saad or eDahab."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class SaleItem(models.Model):
    """One sell quantity, such as 2 × 25 kg, at the dollar price on this sale."""

    sale = models.ForeignKey(
        Sale,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="sale_items",
    )
    stock_size = models.ForeignKey(
        "ProductStockSize",
        on_delete=models.PROTECT,
        related_name="sale_lines",
        null=True,
        blank=True,
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Choose a sell quantity greater than zero.",
            )
        ],
        help_text="The registered sell size, in stock units.",
    )
    count = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="How many must be greater than zero.",
            )
        ],
    )
    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Dollars for one stock unit. This price stays on the sale.",
    )
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    stock_unit = models.CharField(max_length=40)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="sale_item_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(count__gt=0),
                name="sale_item_count_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0),
                name="sale_item_unit_price_nonnegative",
            ),
        ]

    def __str__(self):
        return self.sold_label()

    @property
    def stock_taken(self):
        return (Decimal(self.quantity) * Decimal(self.count)).quantize(Decimal("0.001"))

    def sold_label(self):
        size = f"{self.stock_size.label} · " if self.stock_size_id else ""
        return f"{size}{trim(self.count)} × {trim(self.quantity)} {self.stock_unit}"

    def clean(self):
        if self.product_id:
            if not self.stock_unit:
                self.stock_unit = self.product.stock_unit
            if self.quantity is not None:
                allowed = list(self.product.sale_units.values_list("quantity", flat=True))
                if self.stock_size_id:
                    allowed.extend(
                        Decimal(carton.pieces) for carton in self.stock_size.cartons.all()
                    )
                    if self.stock_size.pieces_per_carton > 1:
                        allowed.append(Decimal(self.stock_size.pieces_per_carton))
                if not any(Decimal(unit) == self.quantity for unit in allowed):
                    raise ValidationError(
                        {
                            "quantity": "Choose one of the quantities this product is sold in."
                        }
                    )
        if (
            self.quantity is not None
            and self.count is not None
            and self.unit_price is not None
        ):
            self.line_total = money(self.quantity * self.count * self.unit_price)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Quotation(models.Model):
    """A price offer. It does not take stock or change what a customer owes."""

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="quotations",
        null=True,
        blank=True,
    )
    customer_name = models.CharField(max_length=180, blank=True)
    quote_date = models.DateField(default=date.today)
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    discount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-quote_date", "-id"]

    def __str__(self):
        return f"{self.party_name()} {self.quote_date}"

    def party_name(self):
        if self.customer_id:
            return self.customer.name
        return self.customer_name or "Customer"

    @property
    def subtotal(self):
        return money(self.total + (self.discount or 0))

    def clean(self):
        self.customer_name = (self.customer_name or "").strip()
        self.notes = (self.notes or "").strip()
        if self.discount is None:
            self.discount = money(0)
        if self.total is None:
            self.total = money(0)
        if not self.customer_id and not self.customer_name:
            raise ValidationError(
                {"customer_name": "Choose a customer or type a name."}
            )
        if (
            self.valid_until
            and self.quote_date
            and self.valid_until < self.quote_date
        ):
            raise ValidationError(
                {"valid_until": "Valid until cannot be before the quotation date."}
            )
        if self.discount < 0:
            raise ValidationError({"discount": "Discount cannot be negative."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def refresh_total(self):
        gross = money(self.items.aggregate(total=Sum("line_total"))["total"])
        discount = money(self.discount or 0)
        if discount > gross:
            discount = gross
            self.discount = discount
        self.total = money(gross - discount)
        self.save(update_fields=["total", "discount", "updated_at"])


class QuotationItem(models.Model):
    """One line on a quotation. Amount is quantity times the rate."""

    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="quotation_items",
    )
    detail = models.CharField(max_length=180, blank=True)
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[
            MinValueValidator(
                Decimal("0.001"),
                message="Quantity must be greater than zero.",
            )
        ],
    )
    rate = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="quotation_item_quantity_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__gte=0),
                name="quotation_item_rate_nonnegative",
            ),
        ]

    def __str__(self):
        return f"{self.product.name} × {trim(self.quantity)}"

    def clean(self):
        self.detail = (self.detail or "").strip()
        if self.quantity is not None and self.rate is not None:
            self.line_total = money(self.quantity * self.rate)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class SaleStockUse(models.Model):
    """Content units taken from one batch for one sale line. Used to put stock back."""

    sale_item = models.ForeignKey(
        SaleItem,
        on_delete=models.CASCADE,
        related_name="batch_uses",
    )
    batch = models.ForeignKey(
        StockBatch,
        on_delete=models.PROTECT,
        related_name="sale_uses",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=3)

    def __str__(self):
        return f"{trim(self.quantity)} from batch {self.batch_id}"


class Expense(models.Model):
    """Money that leaves a shop account for something other than a supplier purchase."""

    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="expenses",
    )
    expense_date = models.DateField(default=date.today)
    description = models.CharField(max_length=180)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.01"),
                message="Amount must be greater than zero.",
            )
        ],
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-expense_date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="expense_amount_positive",
            ),
        ]

    def __str__(self):
        return f"{self.description} ${self.amount}"

    def clean(self):
        self.description = (self.description or "").strip()
        self.notes = (self.notes or "").strip()
        errors = {}
        if not self.description:
            errors["description"] = "Describe what this expense was for."
        if self.account_id and self.account.name not in SHOP_ACCOUNTS:
            errors["account"] = "Choose Saad, eDahab, or Cash."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class CustomerPayment(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="payments"
    )
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="customer_payments"
    )
    payment_date = models.DateField(default=date.today)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-id"]

    def clean(self):
        self.notes = (self.notes or "").strip()
        if self.account_id and self.account.name not in SHOP_ACCOUNTS:
            raise ValidationError({"account": "Choose Saad, eDahab, or Cash."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class CustomerLoan(models.Model):
    """Cash the shop handed the customer. He owes it back."""

    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="loans"
    )
    account = models.ForeignKey(
        Account, on_delete=models.PROTECT, related_name="customer_loans"
    )
    loan_date = models.DateField(default=date.today)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-loan_date", "-id"]

    def clean(self):
        self.notes = (self.notes or "").strip()
        if self.amount is None or self.amount <= 0:
            raise ValidationError({"amount": "Enter an amount greater than zero."})
        if not self.account_id or self.account.name not in SHOP_ACCOUNTS:
            raise ValidationError({"account": "Choose Saad, eDahab, or Cash."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class CustomerDailyPlan(models.Model):
    """How much of the pill fund this customer takes on a day they come."""

    customer = models.OneToOneField(
        Customer,
        on_delete=models.CASCADE,
        related_name="daily_plan",
    )
    MANUAL = "manual"
    AUTO = "auto"
    TAKE_MODES = [
        (MANUAL, "Manual"),
        (AUTO, "Auto"),
    ]

    daily_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("3.00"),
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    take_mode = models.CharField(max_length=10, choices=TAKE_MODES, default=MANUAL)
    auto_since = models.DateField(null=True, blank=True)
    daily_shillings = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Somaliland shillings given each day they come.",
    )

    def clean(self):
        if self.daily_amount is None or self.daily_amount < Decimal("0.01"):
            raise ValidationError({"daily_amount": "Daily amount must be more than zero."})
        if self.take_mode not in dict(self.TAKE_MODES):
            raise ValidationError({"take_mode": "Choose manual or auto."})
        if self.take_mode != self.AUTO:
            self.auto_since = None

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class CustomerDailyEntry(models.Model):
    """Money put into a pill fund, money given back, or a day they did not come."""

    DEPOSIT = "deposit"
    TAKE = "take"
    MISSED = "missed"
    KIND_CHOICES = [
        (DEPOSIT, "Deposit"),
        (TAKE, "Take"),
        (MISSED, "Didn't come"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="daily_entries",
    )
    account = models.ForeignKey(
        Account,
        on_delete=models.PROTECT,
        related_name="daily_entries",
        null=True,
        blank=True,
    )
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    entry_date = models.DateField(default=date.today)
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    days = models.PositiveSmallIntegerField(default=0)
    exchange_rate = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Shillings given for each dollar caught on this deposit.",
    )
    shillings = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    notes = models.TextField(blank=True)
    source = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payouts",
        help_text="The deposit this payment came from, so its rate stays its own.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-entry_date", "-id"]

    def clean(self):
        self.notes = (self.notes or "").strip()
        if self.kind not in dict(self.KIND_CHOICES):
            raise ValidationError({"kind": "Choose deposit, take, or missed."})
        if self.kind == self.MISSED:
            self.amount = money(0)
            self.days = 0
            self.account = None
            if (
                self.customer_id
                and not self.pk
                and self.customer.daily_entries.filter(
                    kind=self.MISSED, entry_date=self.entry_date
                ).exists()
            ):
                raise ValidationError("That day is already marked as didn't come.")
            return
        if self.amount is None or self.amount <= 0:
            raise ValidationError({"amount": "Enter an amount greater than zero."})
        if not self.account_id or self.account.name not in SHOP_ACCOUNTS:
            raise ValidationError({"account": "Choose Saad, eDahab, or Cash."})
        if self.kind == self.DEPOSIT:
            self.days = 0
            if self.exchange_rate is None or self.exchange_rate <= 0:
                raise ValidationError(
                    {"exchange_rate": "Enter how many shillings you give for $1."}
                )
            self.shillings = money(self.amount * self.exchange_rate)
        if self.kind == self.TAKE and self.customer_id and not self.pk:
            left = self.customer.pill_balance()
            if money(self.amount) > left:
                raise ValidationError(
                    {"amount": f"Only ${left} is left in the pill fund."}
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def shilling_label(self):
        if not self.shillings:
            return ""
        return shillings_text(self.shillings)

    @property
    def rate_label(self):
        if not self.exchange_rate:
            return ""
        return shillings_text(self.exchange_rate)


def deposit_pots(customer):
    """Each deposit keeps its own dollars, shillings, and rate.

    A payment is subtracted from the deposit it came from. Older payments
    that were not tied to a deposit are taken from the oldest rate first,
    and never change a later deposit's rate.
    """
    deposits = list(
        customer.daily_entries.filter(kind=CustomerDailyEntry.DEPOSIT)
        .select_related("account")
        .order_by("entry_date", "pk")
    )
    takes = list(
        customer.daily_entries.filter(kind=CustomerDailyEntry.TAKE).order_by("entry_date", "pk")
    )
    pots = []
    for deposit in deposits:
        pots.append(
            {
                "id": deposit.pk,
                "deposit": deposit,
                "rate": deposit.exchange_rate or Decimal("0"),
                "dollars_left": money(deposit.amount),
                "shillings_left": money(deposit.shillings),
                "account": deposit.account,
            }
        )
    by_id = {pot["id"]: pot for pot in pots}
    unassigned = []
    for take in takes:
        pot = by_id.get(take.source_id)
        if pot is None:
            unassigned.append(take)
            continue
        pot["dollars_left"] = money(pot["dollars_left"] - take.amount)
        pot["shillings_left"] = money(pot["shillings_left"] - take.shillings)
    for take in unassigned:
        need_sh = money(take.shillings)
        need_usd = money(take.amount)
        for pot in pots:
            if need_sh <= 0 and need_usd <= 0:
                break
            if pot["shillings_left"] <= 0 and pot["dollars_left"] <= 0:
                continue
            chunk_sh = need_sh if need_sh <= pot["shillings_left"] else pot["shillings_left"]
            if pot["rate"] and pot["rate"] > 0 and chunk_sh > 0:
                chunk_usd = money(Decimal(chunk_sh) / Decimal(pot["rate"]))
                if chunk_usd > pot["dollars_left"]:
                    chunk_usd = pot["dollars_left"]
            else:
                chunk_usd = need_usd if need_usd <= pot["dollars_left"] else pot["dollars_left"]
            pot["shillings_left"] = money(pot["shillings_left"] - chunk_sh)
            pot["dollars_left"] = money(pot["dollars_left"] - chunk_usd)
            need_sh = money(need_sh - chunk_sh)
            need_usd = money(need_usd - chunk_usd)
    for pot in pots:
        if pot["dollars_left"] < 0:
            pot["dollars_left"] = Decimal("0.00")
        if pot["shillings_left"] < 0:
            pot["shillings_left"] = Decimal("0.00")
    return pots


def shillings_remaining(customer):
    return money(sum((pot["shillings_left"] for pot in deposit_pots(customer)), Decimal("0")))


def pill_rate_pots(customer):
    rows = []
    for pot in deposit_pots(customer):
        if pot["shillings_left"] <= 0:
            continue
        rows.append(
            {
                "id": pot["id"],
                "rate_label": shillings_text(pot["rate"]),
                "shillings_label": shillings_text(pot["shillings_left"]),
                "dollars_left": pot["dollars_left"],
                "account_name": pot["account"].name if pot["account"] else "",
            }
        )
    return rows


def charge_one_rate(customer, shillings, deposit_id=None):
    """Convert one payment at one deposit's rate. Never mix two rates."""
    need = money(shillings)
    if need <= 0:
        raise ValidationError("Enter the shillings to give.")
    pots = [
        pot
        for pot in deposit_pots(customer)
        if pot["shillings_left"] > 0 and pot["rate"] and pot["rate"] > 0
    ]
    if not pots:
        raise ValidationError("Not enough shillings left from the dollars you caught.")
    if deposit_id:
        chosen = next((pot for pot in pots if pot["id"] == int(deposit_id)), None)
        if chosen is None:
            raise ValidationError("That deposit has no shillings left at its rate.")
    else:
        chosen = pots[-1]
    if need > chosen["shillings_left"]:
        left = shillings_text(chosen["shillings_left"])
        rate = shillings_text(chosen["rate"])
        if len(pots) > 1 and not deposit_id:
            raise ValidationError(
                f"This rate ($1 = {rate}) has {left} SLSh left. The older deposit keeps its own rate."
            )
        raise ValidationError(f"This rate ($1 = {rate}) has {left} SLSh left.")
    if need == chosen["shillings_left"]:
        usd = chosen["dollars_left"]
    else:
        usd = money(Decimal(need) / Decimal(chosen["rate"]))
    if usd <= 0:
        raise ValidationError("That payment is too small to convert into dollars.")
    if usd > chosen["dollars_left"]:
        raise ValidationError(f"Only ${chosen['dollars_left']} is left at this rate.")
    return chosen, usd


class ShopSettings(models.Model):
    shop_name = models.CharField(max_length=120, default="Kayd Super Store")
    shop_phone = models.CharField(max_length=40, blank=True, default="")
    currency_code = models.CharField(max_length=3, default="USD")
    currency_symbol = models.CharField(max_length=8, default="$")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "shop settings"

    def __str__(self):
        return self.shop_name

    def clean(self):
        self.shop_name = (self.shop_name or "").strip() or "Kayd Super Store"
        self.shop_phone = (self.shop_phone or "").strip()
        self.currency_code = (self.currency_code or "USD").strip().upper()
        self.currency_symbol = (self.currency_symbol or "$").strip() or "$"


class StaffProfile(models.Model):
    OWNER = "owner"
    CASHIER = "cashier"
    ROLE_CHOICES = [(OWNER, "Owner"), (CASHIER, "Cashier")]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=CASHIER)
    can_pos = models.BooleanField(default=True)
    can_purchases = models.BooleanField(default=False)
    can_expenses = models.BooleanField(default=False)
    can_inventory = models.BooleanField(default=False)
    can_products = models.BooleanField(default=False)
    can_accounts = models.BooleanField(default=False)
    can_suppliers = models.BooleanField(default=False)
    can_customers = models.BooleanField(default=False)
    can_reports = models.BooleanField(default=False)
    can_settings = models.BooleanField(default=False)

    class Meta:
        ordering = ["user__username"]

    def __str__(self):
        return f"{self.user.username} ({self.role})"


def get_shop_settings():
    row, _created = ShopSettings.objects.get_or_create(
        pk=1,
        defaults={
            "shop_name": "Kayd Super Store",
            "shop_phone": "252633322568",
            "currency_code": "USD",
            "currency_symbol": "$",
        },
    )
    return row


def get_staff_profile(user):
    if not user or not user.is_authenticated:
        return None
    profile, _created = StaffProfile.objects.get_or_create(
        user=user,
        defaults={
            "role": StaffProfile.OWNER if (user.is_staff or user.is_superuser) else StaffProfile.CASHIER,
            "can_pos": True,
            "can_purchases": user.is_staff or user.is_superuser,
            "can_expenses": user.is_staff or user.is_superuser,
            "can_inventory": user.is_staff or user.is_superuser,
            "can_products": user.is_staff or user.is_superuser,
            "can_accounts": user.is_staff or user.is_superuser,
            "can_suppliers": user.is_staff or user.is_superuser,
            "can_customers": user.is_staff or user.is_superuser,
            "can_reports": user.is_staff or user.is_superuser,
            "can_settings": user.is_staff or user.is_superuser,
        },
    )
    return profile


def user_can(user, permission):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    profile = get_staff_profile(user)
    return bool(profile and getattr(profile, permission, False))


def stock_lots(product):
    """Quantity still on hand for each size and expiry. Blank when nothing has a date."""
    sizes = list(product.stock_sizes.all())
    groups = {}
    for batch in product.batches.all():
        left = Decimal(batch.quantity_left)
        if left <= 0:
            continue
        key = (batch.stock_size_id or 0, batch.expiry_date)
        groups[key] = groups.get(key, Decimal("0")) + left
    if not any(expiry for _size_id, expiry in groups):
        return []

    covered = {}
    for (size_id, _expiry), qty in groups.items():
        covered[size_id] = covered.get(size_id, Decimal("0")) + qty

    lots = []

    def push(size, expiry, qty):
        qty = Decimal(qty).quantize(Decimal("0.001"))
        if qty <= 0:
            return
        lots.append({"size": size, "expiry": expiry, "quantity": qty})

    buckets = [(size.pk, size) for size in sizes] or [(0, None)]
    if sizes and any(size_id == 0 for size_id, _expiry in groups):
        buckets.append((0, None))
    for size_id, size in buckets:
        dated = sorted(
            (expiry, qty)
            for (sid, expiry), qty in groups.items()
            if sid == size_id and expiry is not None
        )
        for expiry, qty in dated:
            push(size, expiry, qty)
        undated = groups.get((size_id, None), Decimal("0"))
        if size is not None:
            extra = Decimal(size.stock_on_hand) - covered.get(size_id, Decimal("0"))
        elif not sizes:
            extra = Decimal(product.stock_on_hand) - covered.get(0, Decimal("0"))
        else:
            extra = Decimal("0")
        if extra < 0:
            extra = Decimal("0")
        push(size, None, undated + extra)
    return lots


def consume_batches(product, content_qty, stock_size=None):
    """Take stock from the matching size that expires soonest. Returns (batch, quantity) rows."""
    left = Decimal(content_qty)
    taken = []
    batches = product.batches.select_for_update().filter(quantity_left__gt=0)
    if stock_size is None:
        batches = batches.filter(stock_size__isnull=True)
    else:
        batches = batches.filter(stock_size_id=stock_size.pk)
    batches = batches.order_by(F("expiry_date").asc(nulls_last=True), "purchased_on", "id")
    for batch in batches:
        if left <= 0:
            break
        piece = min(Decimal(batch.quantity_left), left)
        batch.quantity_left = (Decimal(batch.quantity_left) - piece).quantize(Decimal("0.001"))
        batch.save(update_fields=["quantity_left", "updated_at"])
        taken.append((batch, piece))
        left -= piece
    return taken


def restore_item_content(item, content_qty):
    """Put some of a sale line back on its batches and on the product total."""
    left = Decimal(content_qty)
    for use in item.batch_uses.select_for_update().order_by("-id"):
        if left <= 0:
            break
        piece = min(Decimal(use.quantity), left)
        StockBatch.objects.filter(pk=use.batch_id).update(
            quantity_left=F("quantity_left") + piece
        )
        remaining = (Decimal(use.quantity) - piece).quantize(Decimal("0.001"))
        if remaining <= 0:
            use.delete()
        else:
            use.quantity = remaining
            use.save(update_fields=["quantity"])
        left -= piece
    Product.objects.filter(pk=item.product_id).update(
        stock_on_hand=F("stock_on_hand") + Decimal(content_qty)
    )
    if item.stock_size_id:
        ProductStockSize.objects.filter(pk=item.stock_size_id).update(
            stock_on_hand=F("stock_on_hand") + Decimal(content_qty)
        )


def restore_sale_stock(sale):
    """Put a removed sale back onto the same batches, then onto the product total."""
    for item in sale.items.prefetch_related("batch_uses"):
        for use in item.batch_uses.all():
            StockBatch.objects.filter(pk=use.batch_id).update(
                quantity_left=F("quantity_left") + use.quantity
            )
        Product.objects.filter(pk=item.product_id).update(
            stock_on_hand=F("stock_on_hand") + item.stock_taken
        )
        if item.stock_size_id:
            ProductStockSize.objects.filter(pk=item.stock_size_id).update(
                stock_on_hand=F("stock_on_hand") + item.stock_taken
            )


def ensure_shop_accounts():
    for name in SHOP_ACCOUNTS:
        Account.objects.get_or_create(name=name)
