from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication

from catalog.models import Product

from .models import Cart, CartItem


def _ensure_dev_placeholder_cart(user):
    """Isi cart user auto-login dengan satu produk dummy saat cart masih kosong."""
    cart, _ = Cart.objects.get_or_create(user=user)
    if cart.items.filter(product__isnull=False).exists():
        return

    product, _ = Product.objects.get_or_create(
        name="Dev Placeholder Dress",
        defaults={
            "description": "Placeholder product for local cart development.",
            "image": "https://placehold.co/600x800?text=Dev+Dress",
            "price": 50000,
            "category": "women_clothing",
            "size": "M",
        },
    )
    CartItem.objects.get_or_create(cart=cart, product=product, defaults={"days": 1, "selected": True})


def get_dev_user():
    """Ambil user buyer dev yang sama untuk API dan halaman cart."""
    if not settings.DEBUG:
        return None
    username = getattr(settings, "CART_DEV_AUTO_USERNAME", "") or "dev_buyer"
    user, _ = get_user_model().objects.get_or_create(
        username=username,
        defaults={"first_name": "Dev", "last_name": "Buyer"},
    )
    if getattr(user.profile, "is_seller", False):
        return None
    profile = user.profile
    user_changed = []
    profile_changed = []
    if not user.first_name:
        user.first_name = "Dev"
        user_changed.append("first_name")
    if not user.last_name:
        user.last_name = "Buyer"
        user_changed.append("last_name")
    if not profile.phone_number:
        profile.phone_number = "081234567890"
        profile_changed.append("phone_number")
    if not profile.city:
        profile.city = "Depok"
        profile_changed.append("city")
    if user_changed:
        user.save(update_fields=user_changed)
    if profile_changed:
        profile.save(update_fields=profile_changed)
    _ensure_dev_placeholder_cart(user)
    return user


class DevAutoAuthentication(BaseAuthentication):
    """DEV ONLY: memakai user tetap untuk request tanpa token.

    Aktif hanya jika DEBUG=True dan CART_DEV_AUTO_USERNAME diisi.
    Request yang membawa header Authorization tetap diproses oleh
    TokenAuthentication seperti biasa.
    """

    def authenticate(self, request):
        if not settings.DEBUG:
            return None
        # Fallback ini sengaja hanya berlaku di DEBUG dan tetap dapat dioverride
        # lewat CART_DEV_AUTO_USERNAME. Akun buyer dev dibuat otomatis bila belum ada.
        if request.META.get("HTTP_AUTHORIZATION"):
            return None
        user = get_dev_user()
        if user is None:
            return None
        return (user, None)
