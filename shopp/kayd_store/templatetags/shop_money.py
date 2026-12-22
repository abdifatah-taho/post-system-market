from django import template

from kayd_store.models import money, trim

register = template.Library()


def _currency_symbol():
    try:
        from kayd_store.models import get_shop_settings

        return get_shop_settings().currency_symbol
    except Exception:
        return "$"


@register.filter(name="money")
def money_filter(value):
    amount = money(value)
    return f"{_currency_symbol()}{amount:.2f}"


@register.filter(name="trim")
def trim_filter(value):
    """Show 6 instead of 6.000 for quantities."""
    if value in (None, ""):
        return ""
    try:
        return trim(value)
    except Exception:
        return value