"""One-time Excel import for customers, suppliers, and products."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

from .models import Category, Customer, Product, ProductSaleUnit, Supplier, money

KINDS = ("customers", "suppliers", "products")

SHEET_NAMES = {
    "customers": "Customers",
    "suppliers": "Suppliers",
    "products": "Products",
}

COLUMNS = {
    "customers": [
        "name",
        "phone",
        "address",
        "walk_customer",
        "opening_balance",
        "remind_on",
        "notes",
    ],
    "suppliers": ["name", "phone", "address", "email", "opening_balance", "notes"],
    "products": [
        "name",
        "category",
        "brand",
        "stock_unit",
        "package_unit",
        "package_content",
        "buy_cost",
        "selling_price",
        "low_stock_min",
    ],
}

REQUIRED = {
    "customers": ("name",),
    "suppliers": ("name",),
    "products": (
        "name",
        "category",
        "stock_unit",
        "package_unit",
        "package_content",
    ),
}

ALIASES = {
    "name": "name",
    "customer": "name",
    "customer_name": "name",
    "supplier": "name",
    "supplier_name": "name",
    "product": "name",
    "product_name": "name",
    "magac": "name",
    "phone": "phone",
    "telephone": "phone",
    "tel": "phone",
    "mobile": "phone",
    "address": "address",
    "email": "email",
    "notes": "notes",
    "note": "notes",
    "walk_customer": "walk_customer",
    "walk": "walk_customer",
    "is_walk": "walk_customer",
    "type": "walk_customer",
    "opening_balance": "opening_balance",
    "balance": "opening_balance",
    "owed": "opening_balance",
    "remind_on": "remind_on",
    "remind": "remind_on",
    "reminder": "remind_on",
    "category": "category",
    "qayb": "category",
    "brand": "brand",
    "sumad": "brand",
    "stock_unit": "stock_unit",
    "unit": "stock_unit",
    "package_unit": "package_unit",
    "package": "package_unit",
    "package_content": "package_content",
    "units_in_package": "package_content",
    "content": "package_content",
    "buy_cost": "buy_cost",
    "cost": "buy_cost",
    "selling_price": "selling_price",
    "sell_price": "selling_price",
    "price": "selling_price",
    "low_stock_min": "low_stock_min",
    "low_stock": "low_stock_min",
}

YES = {"yes", "y", "true", "1", "walk", "haa"}
NO = {"no", "n", "false", "0", "account", "credit", "maya"}

SAMPLES = {
    "customers": [
        {
            "name": "Ahmed Ali",
            "phone": "0611111111",
            "address": "Hargeisa",
            "walk_customer": "no",
            "opening_balance": 25,
            "remind_on": "",
            "notes": "Owed from the old book",
        },
        {
            "name": "Amina Hassan",
            "phone": "0622222222",
            "address": "",
            "walk_customer": "no",
            "opening_balance": 0,
            "remind_on": "",
            "notes": "Account customer",
        },
        {
            "name": "Walk Guest",
            "phone": "0633333333",
            "address": "",
            "walk_customer": "yes",
            "opening_balance": 0,
            "remind_on": "",
            "notes": "Walk customer",
        },
    ],
    "suppliers": [
        {
            "name": "Sunrise Trading",
            "phone": "0655112233",
            "address": "Berbera road",
            "email": "sunrise@example.com",
            "opening_balance": 100,
            "notes": "Rice and sugar",
        },
        {
            "name": "Hayat Wholesale",
            "phone": "0644001122",
            "address": "",
            "email": "",
            "opening_balance": 0,
            "notes": "Oil and flour",
        },
    ],
    "products": [
        {
            "name": "Sonkor",
            "category": "Food",
            "brand": "Hayat",
            "stock_unit": "kg",
            "package_unit": "Bag",
            "package_content": 50,
            "buy_cost": 45,
            "selling_price": "1.20",
            "low_stock_min": 5,
        },
        {
            "name": "Bariis",
            "category": "Food",
            "brand": "Sunrise",
            "stock_unit": "kg",
            "package_unit": "Bag",
            "package_content": 25,
            "buy_cost": 22,
            "selling_price": "1.00",
            "low_stock_min": 3,
        },
        {
            "name": "Saliid",
            "category": "Drinks",
            "brand": "",
            "stock_unit": "L",
            "package_unit": "Bottle",
            "package_content": 1,
            "buy_cost": 8,
            "selling_price": 10,
            "low_stock_min": 10,
        },
    ],
}

INSTRUCTIONS = {
    "customers": [
        "Use the Customers sheet. Keep the first row of column names.",
        "Replace the example people with your own list. One customer per row.",
        "walk_customer: yes for a walk customer, no for an account customer who can owe.",
        "opening_balance: dollars they already owed before this system. Use 0 if none.",
        "remind_on: a date like 2026-12-01, or leave it empty.",
        "Type the phone as text so the first 0 stays, for example 0611111111.",
        "Upload this file on Settings. The same name and phone already saved are skipped.",
    ],
    "suppliers": [
        "Use the Suppliers sheet. Keep the first row of column names.",
        "Replace the example rows with your own suppliers. One supplier per row.",
        "Name is required. Email and address can be empty.",
        "opening_balance: dollars you already owed this supplier before this system. Use 0 if none.",
        "A supplier name already in the shop is skipped.",
        "Upload this file on Settings.",
    ],
    "products": [
        "Use the Products sheet. Keep the first row of column names.",
        "Replace the example rows with your own products. One product per row.",
        "category is created when it is new. brand can be empty.",
        "stock_unit is what you count, such as kg, pcs, or L.",
        "package_unit is the package name, such as Bag, Carton, or Bottle.",
        "package_content is how many units are inside one package. 1 bag = 50 kg means 50.",
        "buy_cost is the price of one package. selling_price is the price of one unit.",
        "low_stock_min is optional. Leave it empty if you do not want an alert.",
        "This file does not add stock quantity. Add stock later from Purchases.",
        "The same name and brand in the same category is skipped.",
    ],
}

HEADER_FILL = PatternFill("solid", fgColor="1F6B4A")
HEADER_FONT = Font(color="FFFFFF", bold=True)
MAX_ROWS = 5000
MAX_ERRORS = 20


class ImportResult:
    def __init__(self):
        self.created = 0
        self.skipped = 0
        self.errors = []

    def add_error(self, row_number, text):
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(f"Row {row_number}: {text}")


def sample_bytes(kind):
    if kind not in KINDS:
        raise ValueError("Unknown list.")
    book = Workbook()
    sheet = book.active
    sheet.title = SHEET_NAMES[kind]
    headers = COLUMNS[kind]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    for row in SAMPLES[kind]:
        sheet.append([row.get(header, "") for header in headers])
    for column in sheet.columns:
        letter = column[0].column_letter
        width = 18
        if column[0].value in {"name", "address", "notes", "email"}:
            width = 28
        sheet.column_dimensions[letter].width = width
    phone_at = headers.index("phone") + 1 if "phone" in headers else None
    if phone_at:
        for cell in sheet.iter_rows(min_row=2, min_col=phone_at, max_col=phone_at):
            cell[0].number_format = "@"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    help_sheet = book.create_sheet("How to fill")
    help_sheet["A1"] = "How to fill this file"
    help_sheet["A1"].font = Font(bold=True, size=14)
    for index, line in enumerate(INSTRUCTIONS[kind], start=3):
        help_sheet.cell(index, 1, line)
    help_sheet.column_dimensions["A"].width = 96
    for row in help_sheet.iter_rows(min_row=3, max_row=2 + len(INSTRUCTIONS[kind]), max_col=1):
        row[0].alignment = Alignment(wrap_text=True)

    payload = BytesIO()
    book.save(payload)
    return payload.getvalue()


def write_samples(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for kind in KINDS:
        path = folder / f"kayd-{kind}-sample.xlsx"
        path.write_bytes(sample_bytes(kind))
        paths.append(path)
    return paths


def import_workbook(kind, uploaded):
    if kind not in KINDS:
        raise ValueError("Unknown list.")
    size = getattr(uploaded, "size", None)
    if size and size > 3 * 1024 * 1024:
        raise ValueError("The file is too large. Keep it under 3 MB.")
    try:
        if hasattr(uploaded, "seek"):
            uploaded.seek(0)
        book = load_workbook(uploaded, read_only=True, data_only=False)
    except (BadZipFile, InvalidFileException, OSError, KeyError):
        raise ValueError("This is not a valid Excel file. Download the sample and fill that.")
    try:
        sheet = book[SHEET_NAMES[kind]] if SHEET_NAMES[kind] in book.sheetnames else book.worksheets[0]
        rows = [tuple(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        book.close()
    if not rows:
        raise ValueError("The Excel file is empty.")
    header_index, headers = _find_header(kind, rows)
    result = ImportResult()
    data_rows = rows[header_index + 1 : header_index + 1 + MAX_ROWS]
    for offset, row in enumerate(data_rows, start=header_index + 2):
        if _blank(row):
            continue
        values = _mapped(headers, row)
        try:
            with transaction.atomic():
                saved = _save_row(kind, values)
        except (ValidationError, ValueError, IntegrityError) as exc:
            result.add_error(offset, _error_text(exc))
            continue
        if saved:
            result.created += 1
        else:
            result.skipped += 1
    if len(rows) > header_index + 1 + MAX_ROWS:
        result.add_error(MAX_ROWS + 2, f"Only the first {MAX_ROWS} rows were read.")
    return result


def _find_header(kind, rows):
    for index, row in enumerate(rows[:5]):
        mapped = {}
        for column, cell in enumerate(row):
            field = ALIASES.get(_header_key(cell))
            if field and field not in mapped:
                mapped[field] = column
        if "name" in mapped:
            missing = [name for name in REQUIRED[kind] if name not in mapped]
            if missing:
                raise ValueError(
                    "This file is missing column(s): "
                    + ", ".join(missing)
                    + ". Download the sample and keep the first row."
                )
            return index, mapped
    raise ValueError("Could not find the header row. The first row must include name.")


def _header_key(value):
    text = _text(value).lower().replace("-", " ").replace("/", " ")
    return "_".join(text.split())


def _mapped(headers, row):
    values = {}
    for field, column in headers.items():
        values[field] = row[column] if column < len(row) else None
    return values


def _blank(row):
    return all(_text(cell) == "" for cell in row)


def _text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, Decimal) and value == value.to_integral_value():
        return str(int(value))
    return str(value).strip()


def _decimal(value, places):
    if value is None or _text(value) == "":
        return None
    if isinstance(value, bool):
        raise ValueError("use a number")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, (int, float)):
        number = Decimal(str(value))
    else:
        text = _text(value).replace("$", "").replace(" ", "")
        if "," in text and "." in text:
            text = text.replace(",", "")
        elif "," in text:
            text = text.replace(",", ".")
        try:
            number = Decimal(text)
        except InvalidOperation:
            raise ValueError("use a number")
    quantum = Decimal("0.01") if places == 2 else Decimal("0.001")
    return number.quantize(quantum)


def _date(value):
    if value is None or _text(value) == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("use a date like 2026-12-01")


def _walk(value):
    if isinstance(value, bool):
        return value
    text = _text(value).lower()
    if text in YES:
        return True
    if text in NO or text == "":
        return False
    raise ValueError("walk_customer must be yes or no")


def _money_or_zero(value, label):
    number = _decimal(value, 2)
    if number is None:
        return money(0)
    if number < 0:
        raise ValueError(f"{label} cannot be negative")
    return money(number)


def _error_text(exc):
    if isinstance(exc, ValidationError):
        if hasattr(exc, "message_dict"):
            parts = []
            for field, messages in exc.message_dict.items():
                message = messages[0] if isinstance(messages, (list, tuple)) else messages
                parts.append(str(message))
            if parts:
                return " ".join(parts)
        if getattr(exc, "messages", None):
            return " ".join(str(message) for message in exc.messages)
    return str(exc)


def _save_row(kind, values):
    if kind == "customers":
        return _save_customer(values)
    if kind == "suppliers":
        return _save_supplier(values)
    return _save_product(values)


def _save_customer(values):
    name = _text(values.get("name"))
    if not name:
        raise ValueError("name is required")
    phone = _text(values.get("phone"))
    opening = _money_or_zero(values.get("opening_balance"), "opening_balance")
    existing = Customer.objects.filter(name__iexact=name, phone=phone)
    if existing.exists():
        return False
    customer = Customer(
        name=name,
        phone=phone,
        address=_text(values.get("address")),
        notes=_text(values.get("notes")),
        is_walk=_walk(values.get("walk_customer")),
        opening_balance=opening,
        remind_on=_date(values.get("remind_on")),
    )
    customer.save()
    return True


def _save_supplier(values):
    name = _text(values.get("name"))
    if not name:
        raise ValueError("name is required")
    if Supplier.objects.filter(name__iexact=name).exists():
        return False
    supplier = Supplier(
        name=name,
        phone=_text(values.get("phone")),
        address=_text(values.get("address")),
        email=_text(values.get("email")),
        notes=_text(values.get("notes")),
        opening_balance=_money_or_zero(values.get("opening_balance"), "opening_balance"),
    )
    supplier.save()
    return True


def _save_product(values):
    name = _text(values.get("name"))
    category_name = _text(values.get("category"))
    if not name:
        raise ValueError("name is required")
    if not category_name:
        raise ValueError("category is required")
    stock_unit = _text(values.get("stock_unit"))
    package_unit = _text(values.get("package_unit"))
    if not stock_unit:
        raise ValueError("stock_unit is required")
    if not package_unit:
        raise ValueError("package_unit is required")
    package_content = _decimal(values.get("package_content"), 3)
    if package_content is None or package_content <= 0:
        raise ValueError("package_content must be greater than zero")
    buy_cost = _money_or_zero(values.get("buy_cost"), "buy_cost")
    selling_price = _money_or_zero(values.get("selling_price"), "selling_price")
    low_stock = _decimal(values.get("low_stock_min"), 3)
    if low_stock is not None and low_stock < 0:
        raise ValueError("low_stock_min cannot be negative")
    brand = _text(values.get("brand"))
    category = Category.objects.filter(name__iexact=category_name).first()
    if category is None:
        category = Category(name=category_name)
        category.save()
    taken = Product.objects.filter(
        category=category,
        subcategory__isnull=True,
        name__iexact=name,
        brand__iexact=brand,
    )
    if taken.exists():
        return False
    cost_price = money(0)
    if buy_cost and package_content:
        cost_price = money(Decimal(buy_cost) / Decimal(package_content))
    product = Product(
        name=name,
        category=category,
        brand=brand,
        stock_unit=stock_unit,
        package_unit=package_unit,
        package_content=package_content,
        buy_cost=buy_cost,
        selling_price=selling_price,
        cost_price=cost_price,
        low_stock_min=low_stock,
    )
    product.save()
    ProductSaleUnit.objects.create(
        product=product,
        quantity=Decimal("1"),
        selling_price=selling_price,
    )
    return True
