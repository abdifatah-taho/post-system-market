"""Read a Zaad or eDahab SMS that arrived on the shop phone."""

import hashlib
import hmac
import re
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import SHOP_ACCOUNTS, Account, PaymentSms, money

ZAAD = "zaad"
EDAHAB = "edahab"
ACCOUNT_FOR_SERVICE = {ZAAD: "Saad", EDAHAB: "eDahab"}
SERVICE_FOR_ACCOUNT = {name: service for service, name in ACCOUNT_FOR_SERVICE.items()}

_OUTGOING = re.compile(
    r"u dirtay|u wareejisay|you have sent|you sent|sent to|transferred",
    re.IGNORECASE,
)
_INCOMING = re.compile(
    r"ka heshay|ka heshatay|you have received|\breceived\b",
    re.IGNORECASE,
)
_NOT_RECEIVED = re.compile(r"ma heshay|not received|lama helin", re.IGNORECASE)
_SERVICE_ZAAD = re.compile(r"zaad", re.IGNORECASE)
_SERVICE_EDAHAB = re.compile(r"e[\s\-]?dahab", re.IGNORECASE)
_PHONE = re.compile(r"(?:\+?252)?0?6\d{7,8}")
_REFERENCE = re.compile(
    r"(?:ref(?:erence)?|txn|transaction(?:\s*id)?|lambarka xawaalada|tixraac)"
    r"\s*[:#\-]?\s*([A-Za-z0-9]{4,})",
    re.IGNORECASE,
)
_AMOUNT = (
    r"\$\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?",
    r"(?:USD|US\$)\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?",
    r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*(?:USD|dollars?)",
)


@dataclass(frozen=True)
class ParsedPaymentSms:
    service: str
    account_name: str
    amount: Decimal
    sender_phone: str
    reference: str
    fingerprint: str
    raw_text: str

    def as_dict(self, account_id):
        return {
            "service": self.service,
            "service_label": "Zaad" if self.service == ZAAD else "eDahab",
            "account_name": self.account_name,
            "account_id": account_id,
            "amount": format(self.amount, "f"),
            "sender_phone": self.sender_phone,
            "reference": self.reference,
        }


def split_sms_texts(text):
    raw = (text or "").strip()
    if not raw:
        return []
    chunks = [part.strip() for part in re.split(r"\n\s*\n", raw) if part.strip()]
    if len(chunks) == 1:
        tags = list(re.finditer(r"\[-", raw))
        if len(tags) > 1:
            chunks = []
            for index, tag in enumerate(tags):
                end = tags[index + 1].start() if index + 1 < len(tags) else len(raw)
                piece = raw[tag.start() : end].strip()
                if piece:
                    chunks.append(piece)
    return chunks


def sms_fingerprint(text):
    normal = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha256(normal.encode("utf-8")).hexdigest()


def parse_payment_sms(text):
    raw = (text or "").strip()
    if not raw:
        raise ValidationError("Paste the SMS from the shop phone.")
    if _NOT_RECEIVED.search(raw):
        raise ValidationError("This SMS does not confirm money received.")
    service = _service(raw)
    if service is None:
        raise ValidationError("This SMS is not Zaad or eDahab.")
    incoming = _INCOMING.search(raw)
    outgoing = _OUTGOING.search(raw)
    if outgoing and not incoming:
        raise ValidationError("This SMS is money sent out, not money received.")
    if outgoing and incoming and outgoing.start() < incoming.start():
        raise ValidationError("This SMS is money sent out, not money received.")
    if not incoming:
        raise ValidationError("This SMS does not say money was received.")
    amount = _amount(raw)
    if amount <= 0:
        raise ValidationError("The SMS amount has to be more than zero.")
    phone = _PHONE.search(raw)
    reference = _REFERENCE.search(raw)
    return ParsedPaymentSms(
        service=service,
        account_name=ACCOUNT_FOR_SERVICE[service],
        amount=amount,
        sender_phone=phone.group(0) if phone else "",
        reference=(reference.group(1)[:80] if reference else ""),
        fingerprint=sms_fingerprint(raw),
        raw_text=raw,
    )


def parse_payment_messages(text):
    chunks = split_sms_texts(text)
    if not chunks:
        raise ValidationError("The SMS is empty.")
    return [parse_payment_sms(chunk) for chunk in chunks]


def sms_inbox_token():
    digest = hashlib.sha256(f"{settings.SECRET_KEY}:kayd-sms".encode()).hexdigest()
    return digest[:20]


def inbox_token_ok(token):
    return hmac.compare_digest(sms_inbox_token(), str(token or ""))


def pending_sms():
    return PaymentSms.objects.filter(sale__isnull=True, customer_payment__isnull=True)


def sms_payload(row):
    return {
        "id": row.pk,
        "service": row.service,
        "service_label": "Zaad" if row.service == ZAAD else "eDahab",
        "account_name": row.account.name,
        "account_id": row.account_id,
        "amount": format(row.amount, "f"),
        "sender_phone": row.sender_phone,
        "reference": row.reference,
    }


def receive_payment_sms(raw_text):
    """Store each received Zaad or eDahab SMS once, before it is used."""
    saved = []
    for parsed in parse_payment_messages(raw_text):
        row = PaymentSms.objects.filter(fingerprint=parsed.fingerprint).first()
        if row is None:
            row = attach_payment_sms(parsed, user=None)
        saved.append(row)
    return saved


def claim_pending_for_splits(splits, sms_ids, sale=None, payments_by_account=None):
    """Use an unread shop-phone SMS for each Zaad or eDahab amount. Cash needs none."""
    mobile = [
        (account, money(amount))
        for account, amount in splits
        if account.name in SERVICE_FOR_ACCOUNT
    ]
    if not mobile:
        return []
    wanted = []
    for raw in sms_ids or []:
        if str(raw).isdigit():
            wanted.append(int(raw))
    with transaction.atomic():
        if wanted:
            rows = list(PaymentSms.objects.select_for_update().filter(pk__in=wanted))
            if len(rows) != len(set(wanted)):
                raise ValidationError("That SMS is no longer available.")
        else:
            rows = []
            taken = set()
            for account, amount in mobile:
                row = (
                    PaymentSms.objects.select_for_update()
                    .filter(
                        account=account,
                        amount=amount,
                        sale__isnull=True,
                        customer_payment__isnull=True,
                    )
                    .exclude(pk__in=taken)
                    .order_by("-id")
                    .first()
                )
                if row is None:
                    raise ValidationError(
                        f"No {account.name} SMS for ${amount} has arrived yet."
                    )
                taken.add(row.pk)
                rows.append(row)
        remaining = list(rows)
        claimed = []
        for account, amount in mobile:
            match = next(
                (
                    row
                    for row in remaining
                    if row.account_id == account.pk and row.amount == amount
                ),
                None,
            )
            if match is None:
                raise ValidationError(
                    f"No {account.name} SMS for ${amount} has arrived yet."
                )
            if match.sale_id or match.customer_payment_id:
                raise ValidationError("That SMS was already used for a payment.")
            remaining.remove(match)
            if sale is not None:
                match.sale = sale
            elif payments_by_account is not None:
                match.customer_payment = payments_by_account.get(account.pk)
            match.save(update_fields=["sale", "customer_payment"])
            claimed.append(match)
        return claimed


def attach_payment_sms(parsed, user, sale=None, customer_payment=None):
    account = Account.objects.get(name=parsed.account_name)
    if account.name not in SHOP_ACCOUNTS:
        raise ValidationError("Choose Saad, eDahab, or Cash.")
    try:
        with transaction.atomic():
            return PaymentSms.objects.create(
                raw_text=parsed.raw_text,
                fingerprint=parsed.fingerprint,
                service=parsed.service,
                amount=parsed.amount,
                sender_phone=parsed.sender_phone,
                reference=parsed.reference,
                account=account,
                sale=sale,
                customer_payment=customer_payment,
                created_by=user if getattr(user, "is_authenticated", False) else None,
            )
    except IntegrityError as exc:
        raise ValidationError("That SMS was already used for a payment.") from exc


def _service(text):
    zaad = _SERVICE_ZAAD.search(text)
    edahab = _SERVICE_EDAHAB.search(text)
    if zaad and edahab:
        return ZAAD if zaad.start() < edahab.start() else EDAHAB
    if edahab:
        return EDAHAB
    if zaad:
        return ZAAD
    return None


def _amount(text):
    cut = re.split(r"haraag|hadhaag|balance|your balance", text, maxsplit=1, flags=re.I)[0]
    for pattern in _AMOUNT:
        match = re.search(pattern, cut, re.IGNORECASE)
        if not match:
            continue
        whole = match.group(1).replace(",", "")
        frac = match.group(2) or "00"
        return money(Decimal(f"{whole}.{frac}"))
    raise ValidationError("Could not read the dollar amount from the SMS.")
