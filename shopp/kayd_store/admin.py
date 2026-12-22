from django.contrib import admin

from .models import (
    Account,
    Category,
    Expense,
    Payment,
    Product,
    ProductSaleUnit,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    Subcategory,
    Supplier,
)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at", "updated_at")
    search_fields = ("name",)


@admin.register(Subcategory)
class SubcategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "created_at", "updated_at")
    list_filter = ("category",)
    search_fields = ("name", "category__name")


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "email")
    search_fields = ("name", "phone")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "email", "opening_balance", "created_at")
    search_fields = ("name", "phone", "email")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("payment_date", "account", "supplier", "amount")


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("expense_date", "account", "description", "amount")
    search_fields = ("description",)


class PurchaseItemInline(admin.TabularInline):
    model = PurchaseItem
    extra = 0


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    inlines = [SaleItemInline]
    list_display = ("sale_date", "account", "total")
    readonly_fields = ("total",)


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    inlines = [PurchaseItemInline]
    list_display = ("purchase_date", "supplier", "status", "total")
    readonly_fields = ("status", "total")


class ProductSaleUnitInline(admin.TabularInline):
    model = ProductSaleUnit
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    inlines = [ProductSaleUnitInline]
    list_display = (
        "name",
        "category",
        "subcategory",
        "stock_unit",
        "package_unit",
        "package_content",
        "cost_price",
        "selling_price",
    )
    list_filter = ("category",)
    search_fields = ("name", "stock_unit", "package_unit")
