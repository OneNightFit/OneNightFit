from rest_framework.permissions import BasePermission

class IsBuyer(BasePermission):
    """Cart hanya untuk akun yang bukan seller (sama seperti cart_login_required)."""

    message = "Cart is not available to sellers."

    def has_permission(self, request, view):
        profile = getattr(request.user, "profile", None)
        return not getattr(profile, "is_seller", False)