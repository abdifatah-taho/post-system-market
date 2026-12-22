from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Account, Category, PaymentSms, Product, ProductSaleUnit, Sale, Subcategory
from .payment_sms import parse_payment_sms, receive_payment_sms
from .tests import login_as_owner, open_test_shift, pos_charge_token, sale_items_post


ZAAD_IN = "[-ZAAD-] $10 ayaad ka heshay 252634001122, 15/12/26 9:24PM, haraagaagu waa $120.50."
ZAAD_OUT = "[-ZAAD-] $10 ayaad u dirtay 252634001122, 15/12/26 9:24PM, haraagaagu waa $90."
EDAHAB_IN = "[-eDahab-] Waxaad $6.50 ka heshay 0657778899. Haraagaagu waa $40. Ref: ED889900"


class PaymentSmsParseTests(TestCase):
    def test_zaad_received_sms_maps_to_saad(self):
        parsed = parse_payment_sms(ZAAD_IN)
        self.assertEqual(parsed.service, "zaad")
        self.assertEqual(parsed.account_name, "Saad")
        self.assertEqual(parsed.amount, Decimal("10.00"))
        self.assertEqual(parsed.sender_phone, "252634001122")

    def test_edahab_received_sms_reads_amount_and_reference(self):
        parsed = parse_payment_sms(EDAHAB_IN)
        self.assertEqual(parsed.service, "edahab")
        self.assertEqual(parsed.account_name, "eDahab")
        self.assertEqual(parsed.amount, Decimal("6.50"))
        self.assertEqual(parsed.reference, "ED889900")

    def test_outgoing_zaad_sms_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_payment_sms(ZAAD_OUT)

    def test_unknown_sms_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_payment_sms("Your code is 1234")


class PaymentSmsChargeTests(TestCase):
    def setUp(self):
        login_as_owner(self.client)
        food = Category.objects.create(name="Food")
        grocery = Subcategory.objects.create(category=food, name="Grocery")
        self.sugar = Product.objects.create(
            name="Sugar",
            category=food,
            subcategory=grocery,
            stock_unit="kg",
            package_unit="Bag",
            package_content=Decimal("50"),
            cost_price=Decimal("0.80"),
            selling_price=Decimal("1.20"),
            stock_on_hand=Decimal("50"),
        )
        ProductSaleUnit.objects.create(product=self.sugar, quantity=Decimal("1"))
        self.client.get(reverse("kayd_store:account_list"))
        self.saad = Account.objects.get(name="Saad")
        open_test_shift(self.client)

    def _charge(self, sms):
        page = self.client.get(reverse("kayd_store:pos"))
        return self.client.post(
            reverse("kayd_store:pos"),
            {
                "account": self.saad.pk,
                "sale_date": "2026-12-15",
                "notes": "",
                "amount_paid": "10.00",
                f"pay-{self.saad.pk}": "10.00",
                "charge_token": pos_charge_token(page),
                **sale_items_post(self.sugar, "1", "1", "10.00"),
            },
        )

    def test_zaad_sms_pays_the_saad_account_once(self):
        receive_payment_sms(ZAAD_IN)
        response = self._charge(ZAAD_IN)
        sale = Sale.objects.get()
        self.assertRedirects(response, f"{reverse('kayd_store:pos')}?print={sale.pk}")
        self.assertEqual(sale.account, self.saad)
        self.assertEqual(sale.payments.get().amount, Decimal("10.00"))
        message = PaymentSms.objects.get()
        self.assertEqual(message.sale, sale)
        self.assertEqual(message.amount, Decimal("10.00"))
        self.saad.refresh_from_db()
        self.assertEqual(self.saad.balance, Decimal("10.00"))

        again = self._charge(ZAAD_IN)
        self.assertEqual(again.status_code, 200)
        self.assertContains(again, "has arrived")
        self.assertEqual(Sale.objects.count(), 1)

    def test_zaad_charge_without_sms_is_refused(self):
        response = self._charge("")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "has arrived")
        self.assertFalse(Sale.objects.exists())
