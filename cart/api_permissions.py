from rest_framework.permissions import BasePermission


class IsBuyer(BasePermission):
    """Cart hanya untuk akun buyer. Seller tidak bisa mengakses cart."""

    message = "Cart is not available to sellers."

    def has_permission(self, request, view):
        profile = getattr(request.user, "profile", None)
        return not getattr(profile, "is_seller", False)