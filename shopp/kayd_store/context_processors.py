from .models import StaffProfile, get_shop_settings, get_staff_profile, user_can

_ACCESS_FIELDS = (
    "can_pos",
    "can_purchases",
    "can_expenses",
    "can_inventory",
    "can_products",
    "can_accounts",
    "can_suppliers",
    "can_customers",
    "can_reports",
    "can_settings",
)


def nav_alerts(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {"nav_alert_count": 0}
    from .views import alert_total

    return {"nav_alert_count": alert_total()}


def shop_settings(request):
    user = getattr(request, "user", None)
    try:
        settings_row = get_shop_settings()
    except Exception:
        return {
            "shop_name": "Kayd Store",
            "currency_code": "USD",
            "currency_symbol": "$",
            "staff_can": {field: False for field in _ACCESS_FIELDS},
            "can_manage_users": False,
            "can_settings": False,
        }
    profile = None
    if user and user.is_authenticated:
        try:
            profile = get_staff_profile(request.user)
        except Exception:
            profile = None
    return {
        "shop_name": settings_row.shop_name,
        "shop_phone": getattr(settings_row, "shop_phone", "") or "",
        "currency_code": settings_row.currency_code,
        "currency_symbol": settings_row.currency_symbol,
        "staff_profile": profile,
        "staff_can": {
            field: user_can(request.user, field) if getattr(request, "user", None) else False
            for field in _ACCESS_FIELDS
        },
        "can_manage_users": bool(
            user
            and user.is_authenticated
            and (
                user.is_staff
                or user.is_superuser
                or (profile and profile.role == StaffProfile.OWNER)
            )
        ),
        "can_settings": user_can(request.user, "can_settings")
        if getattr(request, "user", None)
        else False,
    }
