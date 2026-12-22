from django.contrib.auth import logout
from django.shortcuts import redirect, render

from .models import user_can

# First matching prefix wins. Dashboard, alerts, login, and logout stay open.
_PATH_PERMISSIONS = (
    ("/pos", "can_pos"),
    ("/sales", "can_pos"),
    ("/shifts", "can_pos"),
    ("/quotations", "can_pos"),
    ("/products", "can_products"),
    ("/purchases", "can_purchases"),
    ("/expenses", "can_expenses"),
    ("/customers", "can_customers"),
    ("/suppliers", "can_suppliers"),
    ("/inventory", "can_inventory"),
    ("/accounts", "can_accounts"),
    ("/reports", "can_reports"),
    ("/settings", "can_settings"),
)


def permission_for_path(path):
    for prefix, permission in _PATH_PERMISSIONS:
        if path == prefix or path.startswith(prefix + "/"):
            return permission
    return ""


class StaffPermissionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and not user.is_active:
            logout(request)
            return redirect("kayd_store:login")
        permission = permission_for_path(request.path)
        if permission and user and user.is_authenticated and not user_can(user, permission):
            return render(request, "kayd_store/not_allowed.html", status=403)
        return self.get_response(request)
