from django.conf import settings
from rest_framework.permissions import BasePermission


class IsBuyer(BasePermission):
    """Cart hanya untuk akun yang bukan seller (sama seperti cart_login_required).

    Bisa dinonaktifkan selama pengembangan dengan CART_RESTRICT_SELLERS=0.
    Login tetap wajib karena keranjang selalu terikat ke user.
    """

    message = "Cart is not available to sellers."

    def has_permission(self, request, view):
        if not getattr(settings, "CART_RESTRICT_SELLERS", True):
            return True
        profile = getattr(request.user, "profile", None)
        return not getattr(profile, "is_seller", False)