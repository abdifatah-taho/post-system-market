from datetime import date
from decimal import Decimal
from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db.models import Case, When
from django.forms import BaseInlineFormSet, inlineformset_factory

from .models import (
    SHOP_ACCOUNTS,
    Account,
    Category,
    Customer,
    CustomerPayment,
    Expense,
    Product,
    ProductSaleUnit,
    ProductStockSize,
    Purchase,
    Quotation,
    QuotationItem,
    PurchaseItem,
    Sale,
    StockBatch,
    SupplierProduct,
    SupplierReceipt,
    SaleItem,
    Subcategory,
    Supplier,
    money,
    trim,
)


class CategorySubcategorySelect(forms.Select):
    def __init__(self, *args, subcategories=None, **kwargs):
        self.subcategories = {sub.pk: sub for sub in subcategories or []}
        super().__init__(*args, **kwargs)

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        raw = getattr(value, "value", value)
        try:
            subcategory = self.subcategories.get(int(raw))
        except (TypeError, ValueError):
            subcategory = None
        if subcategory:
            option["attrs"]["data-category"] = str(subcategory.category_id)
        return option


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "phone", "address", "email", "opening_balance", "notes"]
        labels = {
            "opening_balance": "Opening balance ($)",
        }
        help_texts = {
            "opening_balance": "What you already owed this supplier in your old book before this system. Use 0 if none.",
        }
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "opening_balance": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "inputmode": "decimal", "placeholder": "0.00"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.initial.get("opening_balance"):
            self.initial["opening_balance"] = "0.00"


class AccountForm(forms.ModelForm):
    class Meta:
        model = Account
        fields = ["name", "phone", "address", "email", "notes"]
        labels = {
            "phone": "Phone / account number",
        }
        help_texts = {
            "phone": "Mobile money number customers send money to (Saad, eDahab).",
        }
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["name"].disabled = True


class PaymentAccountsForm(forms.Form):
    """Shop contact + Saad / eDahab / Cash phone or account numbers."""

    shop_name = forms.CharField(
        label="Shop name",
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "Kayd Super Store"}),
    )
    shop_phone = forms.CharField(
        label="Telephone",
        required=False,
        max_length=40,
        help_text="Shown on invoices (WhatsApp / call).",
        widget=forms.TextInput(
            attrs={
                "placeholder": "e.g. 252633322568",
                "inputmode": "tel",
                "autocomplete": "tel",
            }
        ),
    )

    def __init__(self, *args, accounts=None, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.accounts = list(accounts or [])
        self.shop = shop
        if shop is not None and not self.is_bound:
            self.fields["shop_name"].initial = shop.shop_name
            self.fields["shop_phone"].initial = shop.shop_phone
        for account in self.accounts:
            key = f"phone_{account.pk}"
            if account.name == "Cash":
                help_text = "Optional — leave blank for cash till."
            else:
                help_text = f"Number customers pay into for {account.name}."
            self.fields[key] = forms.CharField(
                label=account.name,
                required=False,
                max_length=40,
                initial=account.phone,
                help_text=help_text,
                widget=forms.TextInput(
                    attrs={
                        "placeholder": "e.g. 63xxxxxxx",
                        "inputmode": "tel",
                        "autocomplete": "tel",
                    }
                ),
            )

    def save(self):
        from .models import get_shop_settings

        shop = self.shop or get_shop_settings()
        shop.shop_name = (self.cleaned_data.get("shop_name") or "").strip() or shop.shop_name
        shop.shop_phone = (self.cleaned_data.get("shop_phone") or "").strip()
        shop.save()
        updated = [shop]
        for account in self.accounts:
            phone = (self.cleaned_data.get(f"phone_{account.pk}") or "").strip()
            if account.phone != phone:
                account.phone = phone
                account.save(update_fields=["phone", "updated_at"])
                updated.append(account)
        return updated


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]


class SubcategoryForm(forms.ModelForm):
    class Meta:
        model = Subcategory
        fields = ["category", "name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "category",
            "brand",
            "package_unit",
            "stock_unit",
            "package_content",
            "buy_cost",
            "selling_price",
            "low_stock_min",
        ]
        labels = {
            "name": "Product name / Magaca alaabta",
            "category": "Category / Qaybta",
            "brand": "Brand / Sumadda",
            "package_unit": "Package / Xirmada",
            "stock_unit": "Unit / Unugga",
            "package_content": "How many units in one package / Hal xirmo imisa unug",
            "buy_cost": "Cost you pay / Qiimaha layga siiyo",
            "selling_price": "Sell price / Qiimaha aan ku iibiyo",
            "low_stock_min": "Lowest stock / Kaydka ugu yar",
        }
        help_texts = {
            "brand": "One product is one brand. The same name with another brand is a second product. / Hal alaab, hal sumad.",
            "package_unit": "Bag, Carton, Bottle. / Bac, Kartoon, Dhalo.",
            "stock_unit": "kg, pcs, or L. / kg, xabo, ama L.",
            "package_content": "Example: 1 bag = 50 kg, or 1 carton = 12 pcs.",
            "buy_cost": "Price of one package. Optional. / Qiimaha hal xirmo. Ikhtiyaari.",
            "selling_price": "Price of one unit. Optional. / Qiimaha hal unug. Ikhtiyaari.",
            "low_stock_min": "Alert when packages on hand fall below this. Optional. / Digniin. Ikhtiyaari.",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Sonkor / Saliid"}),
            "stock_unit": forms.TextInput(
                attrs={"placeholder": "kg", "list": "stock-units"}
            ),
            "package_unit": forms.TextInput(
                attrs={"placeholder": "Bag", "list": "package-units"}
            ),
            "brand": forms.TextInput(attrs={"placeholder": "Hayat / Sunrise"}),
            "buy_cost": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "placeholder": "50"}
            ),
            "selling_price": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "placeholder": "1.20"}
            ),
            "low_stock_min": forms.NumberInput(
                attrs={"step": "0.001", "min": "0", "placeholder": "5"}
            ),
            "package_content": forms.NumberInput(
                attrs={"step": "0.001", "min": "0.001", "placeholder": "50"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")
        self.fields["brand"].required = False
        self.fields["buy_cost"].required = False
        self.fields["selling_price"].required = False
        self.fields["low_stock_min"].required = False
        if self.instance and self.instance.pk:
            self.initial["package_content"] = trim(self.instance.package_content)
        order = [
            "name",
            "category",
            "brand",
            "stock_unit",
            "package_unit",
            "package_content",
            "low_stock_min",
            "buy_cost",
            "selling_price",
        ]
        self.order_fields(order)

    def clean_buy_cost(self):
        value = self.cleaned_data.get("buy_cost")
        if value in (None, ""):
            return money(0)
        return money(value)

    def clean_selling_price(self):
        value = self.cleaned_data.get("selling_price")
        if value in (None, ""):
            return money(0)
        return money(value)

    def save(self, commit=True):
        product = super().save(commit=False)
        if product.cost_price is None:
            product.cost_price = money(0)
        if product.selling_price is None:
            product.selling_price = money(0)
        if product.buy_cost and product.package_content:
            product.cost_price = money(
                Decimal(product.buy_cost) / Decimal(product.package_content)
            )
        if commit:
            product.save()
        return product


class ProductSaleUnitForm(forms.ModelForm):
    class Meta:
        model = ProductSaleUnit
        fields = ["quantity", "selling_price"]
        labels = {
            "quantity": "Sell size / Cabbirka iibka",
            "selling_price": "Price / Qiimaha",
        }
        widgets = {
            "selling_price": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "placeholder": "18", "inputmode": "decimal"}
            ),
            "quantity": forms.NumberInput(
                attrs={
                    "step": "0.001",
                    "min": "0.001",
                    "placeholder": "25",
                    "inputmode": "decimal",
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["selling_price"].required = False
        if self.instance and self.instance.pk and self.instance.quantity is not None:
            self.initial["quantity"] = trim(self.instance.quantity)
            self.initial["selling_price"] = trim(self.instance.selling_price)

    def clean_selling_price(self):
        value = self.cleaned_data.get("selling_price")
        if value in (None, ""):
            return money(0)
        return money(value)


class BaseProductSaleUnitFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen = []
        kept = 0
        for form in self.forms:
            cleaned = getattr(form, "cleaned_data", None)
            if not cleaned or cleaned.get("DELETE"):
                continue
            quantity = cleaned.get("quantity")
            if quantity is None:
                continue
            quantity = Decimal(quantity)
            kept += 1
            if quantity in seen:
                raise ValidationError("Enter each sell quantity once.")
            seen.append(quantity)
        if kept == 0:
            # Empty is OK — we add a default sell size of 1 on save.
            return


ProductSaleUnitFormSet = inlineformset_factory(
    Product,
    ProductSaleUnit,
    form=ProductSaleUnitForm,
    formset=BaseProductSaleUnitFormSet,
    extra=3,
    can_delete=True,
)


class ProductStockSizeForm(forms.ModelForm):
    class Meta:
        model = ProductStockSize
        fields = ["label", "selling_price"]
        labels = {
            "label": "Geli cabbirka, tusaale: 1L, 1kg, 500ml, 250g",
            "selling_price": "Geli qiimaha hal xabo lagu iibinayo",
        }
        widgets = {
            "label": forms.TextInput(
                attrs={"placeholder": "1 L", "maxlength": "40"}
            ),
            "selling_price": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "placeholder": "2.00", "inputmode": "decimal"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["label"].required = False
        self.fields["selling_price"].required = False
        if self.instance and self.instance.pk and self.instance.selling_price is not None:
            self.initial["selling_price"] = trim(self.instance.selling_price)
        elif not getattr(self.instance, "pk", None):
            self.initial["selling_price"] = ""

    def clean_label(self):
        return (self.cleaned_data.get("label") or "").strip()

    def clean_selling_price(self):
        value = self.cleaned_data.get("selling_price")
        if value in (None, ""):
            return money(0)
        return money(value)

    def clean(self):
        cleaned = super().clean()
        label = (cleaned.get("label") or "").strip()
        if not label and not self.instance.pk:
            return {}
        if self.instance.pk and not label and not cleaned.get("DELETE"):
            self.add_error("label", "Size is required.")
        return cleaned

    def _post_clean(self):
        label = ""
        if self.cleaned_data:
            label = (self.cleaned_data.get("label") or "").strip()
        if not label and not self.instance.pk:
            self.cleaned_data = {}
            return
        super()._post_clean()

    def save(self, commit=True):
        if not (self.cleaned_data.get("label") or "").strip():
            return self.instance
        return super().save(commit=commit)


class BaseProductStockSizeFormSet(BaseInlineFormSet):
    def validate_unique(self):
        # Empty boxes are not saved, so several blank rows are not duplicates.
        blanks = []
        for form in self.forms:
            cleaned = getattr(form, "cleaned_data", None)
            if not cleaned:
                continue
            if not (cleaned.get("label") or "").strip() and not form.instance.pk:
                blanks.append(form)
        kept = self.forms
        self.forms = [form for form in self.forms if form not in blanks]
        try:
            super().validate_unique()
        finally:
            self.forms = kept

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        seen = set()
        for form in self.forms:
            cleaned = getattr(form, "cleaned_data", None)
            if not cleaned:
                continue
            if cleaned.get("DELETE") and form.instance.pk:
                if form.instance.stock_on_hand and form.instance.stock_on_hand > 0:
                    raise ValidationError(
                        f"Cannot remove {form.instance.label} while it still has stock."
                    )
                if form.instance.sale_lines.exists() or form.instance.purchase_lines.exists() or form.instance.batches.exists():
                    raise ValidationError(
                        f"Cannot remove {form.instance.label} because a purchase or sale already used it."
                    )
                continue
            label = (cleaned.get("label") or "").strip()
            if not label:
                continue
            key = label.casefold()
            if key in seen:
                raise ValidationError("Write each size once, such as 2L and 5L.")
            seen.add(key)


ProductStockSizeFormSet = inlineformset_factory(
    Product,
    ProductStockSize,
    form=ProductStockSizeForm,
    formset=BaseProductStockSizeFormSet,
    extra=1,
    can_delete=True,
)


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = ["supplier", "purchase_date", "notes"]
        widgets = {
            "purchase_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier"].queryset = Supplier.objects.order_by("name")
        self.fields["supplier"].required = True
        self.fields["supplier"].empty_label = "Choose a supplier"
        if not self.instance.pk and not self.initial.get("purchase_date"):
            self.initial["purchase_date"] = date.today().isoformat()


class PurchaseItemForm(forms.ModelForm):
    unit = forms.ChoiceField(choices=[("", "—")])

    class Meta:
        model = PurchaseItem
        fields = ["product", "quantity", "unit"]
        widgets = {
            "quantity": forms.NumberInput(
                attrs={"step": "0.001", "min": "0.001", "placeholder": "Quantity"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.order_by("name")
        self.fields["product"].empty_label = "Product"
        product = None
        if self.is_bound:
            raw = self.data.get(self.add_prefix("product"))
            if str(raw).isdigit():
                product = Product.objects.filter(pk=raw).first()
        elif self.instance.pk:
            product = self.instance.product
        if product:
            self.fields["unit"].choices = [(unit, unit) for unit in product.unit_choices()]

    def save(self, commit=True):
        item = super().save(commit=False)
        product = item.product
        item.stock_unit = product.stock_unit
        item.package_unit = product.package_unit
        item.package_content = product.package_content
        # Cost & sell are set when goods are received — not when ordering.
        if item.unit_cost is None:
            item.unit_cost = money(0)
        if item.sell_price is None:
            item.sell_price = money(0)
        if not item.pk:
            item.unit_cost = money(0)
            item.sell_price = money(0)
            item.line_total = money(0)
        else:
            item.line_total = money(item.quantity * item.unit_cost)
        if item.received_quantity is None:
            item.received_quantity = Decimal("0")
        if commit:
            item.save()
        return item


class BasePurchaseItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        kept = 0
        for form in self.forms:
            cleaned = getattr(form, "cleaned_data", None)
            if not cleaned or cleaned.get("DELETE"):
                continue
            if cleaned.get("product") and cleaned.get("quantity"):
                kept += 1
        if kept == 0:
            raise ValidationError("Add at least one product.")


PurchaseItemFormSet = inlineformset_factory(
    Purchase,
    PurchaseItem,
    form=PurchaseItemForm,
    formset=BasePurchaseItemFormSet,
    extra=1,
    can_delete=True,
)


class StockAdjustForm(forms.Form):
    quantity = forms.DecimalField(
        min_value=Decimal("0"),
        max_digits=14,
        decimal_places=3,
        widget=forms.NumberInput(
            attrs={
                "step": "0.001",
                "min": "0",
                "inputmode": "decimal",
                "placeholder": "On hand",
            }
        ),
    )

    def __init__(self, *args, product=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.product = product
        self.fields["quantity"].label = (
            f"On hand ({product.stock_unit})" if product else "On hand"
        )
        if product is not None and not self.is_bound and "quantity" not in self.initial:
            self.initial["quantity"] = trim(product.stock_on_hand)


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["account", "expense_date", "description", "amount", "notes"]
        widgets = {
            "expense_date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(
                attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}
            ),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = Account.objects.filter(
            name__in=SHOP_ACCOUNTS
        ).order_by(
            Case(*[When(name=name, then=index) for index, name in enumerate(SHOP_ACCOUNTS)])
        )
        self.fields["account"].empty_label = "Choose an account"
        self.fields["amount"].label = "Amount ($)"
        if not self.instance.pk and not self.initial.get("expense_date"):
            self.initial["expense_date"] = date.today().isoformat()


class SaleForm(forms.ModelForm):
    amount_paid = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        max_digits=14,
        decimal_places=2,
        label="Amount paid ($)",
        widget=forms.NumberInput(
            attrs={
                "step": "0.01",
                "min": "0",
                "inputmode": "decimal",
                "placeholder": "Amount paid",
            }
        ),
    )

    class Meta:
        model = Sale
        fields = ["account", "customer", "sale_date", "delivered_by", "notes"]
        widgets = {
            "sale_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = Account.objects.filter(
            name__in=SHOP_ACCOUNTS
        ).order_by(
            Case(*[When(name=name, then=index) for index, name in enumerate(SHOP_ACCOUNTS)])
        )
        self.fields["account"].required = True
        self.fields["account"].empty_label = "Choose an account"
        self.fields["customer"].queryset = Customer.objects.order_by("name")
        self.fields["customer"].required = False
        self.fields["customer"].empty_label = "Walk-in"
        self.fields["delivered_by"].required = False
        if not self.instance.pk and not self.initial.get("sale_date"):
            self.initial["sale_date"] = date.today().isoformat()
        if self.instance.pk and not self.is_bound:
            self.initial["amount_paid"] = self.instance.amount_paid


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "phone", "address", "is_walk", "opening_balance", "remind_on", "notes"]
        labels = {
            "opening_balance": "Opening balance ($)",
            "is_walk": "Walk customer",
            "remind_on": "Remind me on",
        }
        help_texts = {
            "opening_balance": "What they already owed in your old book before this system. Use 0 if none.",
            "is_walk": "Tick for walk customers (name + phone). Leave unticked for account / credit customers.",
            "remind_on": "Alert on this day if they still owe. Leave empty for no reminder.",
        }
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "opening_balance": forms.NumberInput(
                attrs={"step": "0.01", "min": "0", "inputmode": "decimal", "placeholder": "0.00"}
            ),
            "remind_on": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk and not self.initial.get("opening_balance"):
            self.initial["opening_balance"] = "0.00"
        if not self.instance.pk:
            self.initial["is_walk"] = False


class CustomerPaymentForm(forms.ModelForm):
    class Meta:
        model = CustomerPayment
        fields = ["account", "amount", "payment_date", "notes"]
        widgets = {
            "payment_date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(
                attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}
            ),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, customer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.customer = customer
        self.fields["account"].queryset = Account.objects.filter(
            name__in=SHOP_ACCOUNTS
        ).order_by(
            Case(*[When(name=name, then=index) for index, name in enumerate(SHOP_ACCOUNTS)])
        )
        self.fields["account"].empty_label = "Choose an account"
        self.fields["amount"].label = "Amount ($)"
        if not self.instance.pk and not self.initial.get("payment_date"):
            self.initial["payment_date"] = date.today().isoformat()

    def save(self, commit=True):
        payment = super().save(commit=False)
        if self.customer is not None:
            payment.customer = self.customer
        if commit:
            payment.save()
        return payment


class RoundedUnitPriceField(forms.DecimalField):
    """Keep six decimal places so a browser float like 0.7999999999999999 becomes 0.80."""

    def to_python(self, value):
        value = super().to_python(value)
        if value in self.empty_values:
            return value
        return Decimal(value).quantize(Decimal("0.000001"))


class SaleItemForm(forms.ModelForm):
    quantity = forms.ChoiceField(choices=[("", "—")])
    unit_price = RoundedUnitPriceField(
        min_value=Decimal("0"),
        max_digits=14,
        decimal_places=6,
        label="Price ($)",
        widget=forms.NumberInput(
            attrs={
                "step": "0.01",
                "min": "0",
                "inputmode": "decimal",
                "placeholder": "Price",
            }
        ),
    )

    class Meta:
        model = SaleItem
        fields = ["product", "stock_size", "quantity", "count", "unit_price"]
        widgets = {
            "count": forms.NumberInput(
                attrs={"step": "0.001", "min": "0.001", "placeholder": "How many"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.order_by("name")
        self.fields["product"].empty_label = "Product"
        self.fields["stock_size"].queryset = ProductStockSize.objects.all()
        self.fields["stock_size"].required = False
        self.fields["stock_size"].empty_label = "Size"
        self.fields["quantity"].label = "Size"
        self.fields["count"].label = "How many"
        self.fields["unit_price"].label = "Price ($)"
        product = None
        if self.is_bound:
            raw = self.data.get(self.add_prefix("product"))
            if str(raw).isdigit():
                product = Product.objects.filter(pk=raw).first()
        elif self.instance.pk:
            product = self.instance.product
        if product:
            choices = [
                (trim(unit.quantity), f"{trim(unit.quantity)} {product.stock_unit}")
                for unit in product.sale_units.all()
            ]
            seen = {value for value, _label in choices}
            for size in product.stock_sizes.all():
                counts = [int(carton.pieces) for carton in size.cartons.all()]
                if size.pieces_per_carton and size.pieces_per_carton > 1:
                    counts.append(int(size.pieces_per_carton))
                for per in counts:
                    value = trim(Decimal(per))
                    if value in seen:
                        continue
                    choices.append((value, f"{value} {product.stock_unit}"))
                    seen.add(value)
            self.fields["quantity"].choices = choices

    def clean_quantity(self):
        return Decimal(self.cleaned_data["quantity"])

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get("product")
        size = cleaned.get("stock_size")
        if product and size and size.product_id != product.pk:
            self.add_error("stock_size", "Choose a size of this product.")
        elif product and not size and product.stock_sizes.exists():
            self.add_error("stock_size", f"Choose the size of {product.name} you are selling.")
        quantity = cleaned.get("quantity")
        if product and size and quantity is not None:
            known = list(product.sale_units.values_list("quantity", flat=True))
            known.extend(Decimal(carton.pieces) for carton in size.cartons.all())
            if size.pieces_per_carton and size.pieces_per_carton > 1:
                known.append(Decimal(size.pieces_per_carton))
            if not any(Decimal(unit) == quantity for unit in known):
                self.add_error("quantity", "Choose a bottle or a carton of this size.")
        return cleaned

    def save(self, commit=True):
        item = super().save(commit=False)
        item.stock_unit = item.product.stock_unit
        item.line_total = money(item.quantity * item.count * item.unit_price)
        if commit:
            item.save()
        return item


class BaseSaleItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        kept = 0
        for form in self.forms:
            cleaned = getattr(form, "cleaned_data", None)
            if not cleaned or cleaned.get("DELETE"):
                continue
            if cleaned.get("product") and cleaned.get("quantity") and cleaned.get("count"):
                kept += 1
        if kept == 0:
            raise ValidationError("Add at least one product.")


SaleItemFormSet = inlineformset_factory(
    Sale,
    SaleItem,
    form=SaleItemForm,
    formset=BaseSaleItemFormSet,
    extra=1,
    can_delete=True,
)


class StockBatchForm(forms.ModelForm):
    amount_paid = forms.DecimalField(
        required=False,
        min_value=Decimal("0"),
        decimal_places=2,
        max_digits=14,
        label="Amount paid now",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0", "placeholder": "0"}),
    )
    pay_account = forms.ModelChoiceField(
        queryset=Account.objects.none(),
        required=False,
        label="Payment method",
        empty_label="Choose Saad, eDahab, or Cash",
    )

    class Meta:
        model = StockBatch
        fields = [
            "product",
            "stock_size",
            "supplier",
            "quantity",
            "cost",
            "purchased_on",
            "expiry_date",
            "alert_days",
            "receipt",
        ]
        labels = {
            "stock_size": "Cabbirka aad soo iibsanayso (ikhtiyaari)",
            "quantity": "Quantity (buy units)",
            "cost": "Cost per buy unit",
            "purchased_on": "Date purchased",
            "expiry_date": "Expiry date",
            "alert_days": "Warn this many days before expiry",
            "receipt": "Receipt / invoice",
        }
        widgets = {
            "purchased_on": forms.DateInput(attrs={"type": "date"}),
            "expiry_date": forms.DateInput(attrs={"type": "date"}),
            "quantity": forms.NumberInput(attrs={"step": "0.001", "min": "0.001"}),
            "cost": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "alert_days": forms.NumberInput(attrs={"min": "0", "step": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.order_by("name")
        self.fields["stock_size"].queryset = ProductStockSize.objects.select_related(
            "product"
        ).order_by("product__name", "id")
        self.fields["stock_size"].required = False
        self.fields["stock_size"].empty_label = "Dooro cabbirka (ikhtiyaari)"
        self.fields["supplier"].queryset = Supplier.objects.order_by("name")
        self.fields["expiry_date"].required = False
        self.fields["receipt"].required = False
        self.fields["pay_account"].queryset = Account.objects.filter(
            name__in=SHOP_ACCOUNTS
        ).order_by("name")
        if self.instance and self.instance.pk:
            self.fields["amount_paid"].disabled = True
            self.fields["pay_account"].disabled = True
            self.fields["product"].disabled = True
            self.fields["supplier"].disabled = True

    def clean(self):
        cleaned = super().clean()
        paid = cleaned.get("amount_paid") or Decimal("0")
        quantity = cleaned.get("quantity")
        cost = cleaned.get("cost")
        if quantity is not None and cost is not None and paid > money(quantity * cost):
            self.add_error("amount_paid", "Paid now cannot be more than the purchase total.")
        if paid > 0 and not cleaned.get("pay_account"):
            self.add_error("pay_account", "Choose Saad, eDahab, or Cash.")
        product = cleaned.get("product")
        size = cleaned.get("stock_size")
        if product and size and size.product_id != product.pk:
            self.add_error("stock_size", "Dooro cabbir ka mid ah alaabtan.")
        return cleaned


class SupplierProductsForm(forms.Form):
    products = forms.ModelMultipleChoiceField(
        queryset=Product.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Products this supplier brings",
    )

    def __init__(self, *args, supplier=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.supplier = supplier
        self.fields["products"].queryset = Product.objects.order_by("name")
        if supplier is not None and not self.is_bound:
            self.initial["products"] = supplier.product_links.values_list("product_id", flat=True)

    def save(self):
        chosen = set(self.cleaned_data["products"])
        current = {
            link.product_id: link for link in self.supplier.product_links.all()
        }
        for product_id, link in current.items():
            if product_id not in {product.pk for product in chosen}:
                link.delete()
        for product in chosen:
            SupplierProduct.objects.get_or_create(supplier=self.supplier, product=product)


class SupplierReceiptForm(forms.ModelForm):
    class Meta:
        model = SupplierReceipt
        fields = ("kind", "payment", "purchase", "file")
        labels = {
            "kind": "This receipt is for",
            "payment": "Payment",
            "purchase": "Goods on hand",
            "file": "Receipt file",
        }

    def __init__(self, *args, supplier=None, **kwargs):
        self.supplier = supplier
        super().__init__(*args, **kwargs)
        self.instance.supplier = supplier
        payments = supplier.payments.select_related("account")
        purchases = (
            supplier.purchases.filter(items__received_quantity__gt=0)
            .distinct()
            .order_by("-purchase_date", "-id")
        )
        self.fields["payment"].queryset = payments
        self.fields["payment"].required = False
        self.fields["payment"].empty_label = "Choose a payment"
        self.fields["payment"].label_from_instance = (
            lambda payment: f"{payment.payment_date} · {payment.account.name} · ${payment.amount}"
        )
        self.fields["purchase"].queryset = purchases
        self.fields["purchase"].required = False
        self.fields["purchase"].empty_label = "Choose received goods"
        self.fields["purchase"].label_from_instance = (
            lambda purchase: f"{purchase.purchase_date} · ${purchase.total} on hand"
        )
        self.fields["file"].widget.attrs["accept"] = ".jpg,.jpeg,.png,.webp,.pdf"
        if not payments.exists():
            self.fields["payment"].help_text = "No payments yet. Pay this supplier first."
        if not purchases.exists():
            self.fields["purchase"].help_text = "No goods on hand yet. Receive the purchase first."

    def clean_file(self):
        upload = self.cleaned_data["file"]
        suffix = Path(upload.name).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".pdf"}:
            raise ValidationError("Upload a photo (JPG, PNG, WEBP) or a PDF.")
        if upload.size > 8 * 1024 * 1024:
            raise ValidationError("Receipt must be 8 MB or smaller.")
        return upload

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        if kind == SupplierReceipt.PAYMENT:
            cleaned["purchase"] = None
            self.instance.purchase_id = None
            if not cleaned.get("payment"):
                self.add_error("payment", "Choose the payment this receipt belongs to.")
        elif kind == SupplierReceipt.STOCK:
            cleaned["payment"] = None
            self.instance.payment_id = None
            if not cleaned.get("purchase"):
                self.add_error("purchase", "Choose the received goods this receipt belongs to.")
        return cleaned


class QuotationForm(forms.ModelForm):
    class Meta:
        model = Quotation
        fields = (
            "customer",
            "customer_name",
            "quote_date",
            "valid_until",
            "discount",
            "notes",
        )
        labels = {
            "customer": "Customer",
            "customer_name": "Name if they are not saved",
            "quote_date": "Date",
            "valid_until": "Valid until",
            "discount": "Discount",
            "notes": "Note on the sheet",
        }
        widgets = {
            "quote_date": forms.DateInput(attrs={"type": "date"}),
            "valid_until": forms.DateInput(attrs={"type": "date"}),
            "discount": forms.NumberInput(attrs={"min": "0", "step": "0.01"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
            "customer_name": forms.TextInput(attrs={"placeholder": "Type a name"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["customer"].required = False
        self.fields["customer"].queryset = Customer.objects.order_by("name")
        self.fields["customer"].empty_label = "Choose a saved customer"
        self.fields["customer_name"].required = False
        self.fields["valid_until"].required = False
        self.fields["discount"].required = False
        self.fields["notes"].required = False


class QuotationItemForm(forms.ModelForm):
    class Meta:
        model = QuotationItem
        fields = ("product", "detail", "quantity", "rate")
        widgets = {
            "detail": forms.TextInput(attrs={"placeholder": "Size, such as 50 kg"}),
            "quantity": forms.NumberInput(
                attrs={"min": "0.001", "step": "0.001", "data-quote-qty": "1"}
            ),
            "rate": forms.NumberInput(
                attrs={"min": "0", "step": "0.01", "data-quote-rate": "1"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].required = False
        self.fields["product"].queryset = Product.objects.order_by("name")
        self.fields["detail"].required = False
        self.fields["quantity"].required = False
        self.fields["rate"].required = False

    def clean(self):
        cleaned = super().clean()
        if not cleaned or cleaned.get("DELETE"):
            return cleaned
        product = cleaned.get("product")
        quantity = cleaned.get("quantity")
        rate = cleaned.get("rate")
        detail = (cleaned.get("detail") or "").strip()
        if not product and quantity is None and rate is None and not detail:
            return cleaned
        if not product:
            self.add_error("product", "Choose a product.")
        if quantity is None or quantity <= 0:
            self.add_error("quantity", "Enter a quantity.")
        if rate is None or rate < 0:
            self.add_error("rate", "Enter a rate.")
        return cleaned


class BaseQuotationItemFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        kept = 0
        for form in self.forms:
            data = getattr(form, "cleaned_data", None) or {}
            if not data or data.get("DELETE"):
                continue
            if data.get("product"):
                kept += 1
        if kept < 1:
            raise ValidationError("Add at least one product.")


QuotationItemFormSet = inlineformset_factory(
    Quotation,
    QuotationItem,
    form=QuotationItemForm,
    formset=BaseQuotationItemFormSet,
    extra=1,
    can_delete=True,
)


class ShopSignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = ""
        self.fields["password1"].help_text = ""
        self.fields["password1"].label = "Password"
        self.fields["password2"].help_text = ""
        self.fields["password2"].label = "Confirm password"
