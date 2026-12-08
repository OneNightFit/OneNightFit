from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication

DEV_BUYER_DEFAULT_USERNAME = "dev_buyer"

# Data dummy untuk akun dev. Hanya dipakai saat DEBUG=True.
DEV_PROFILE = {
    "first_name": "John",
    "last_name": "Doe",
    "phone_number": "+6281234437700",
    "city": "Depok",
}

def _sync_dev_profile(user):
    """Menyamakan data akun dev dengan DEV_PROFILE, hanya menulis jika ada perbedaan."""
    user_changed = []
    for field in ("first_name", "last_name"):
        if getattr(user, field) != DEV_PROFILE[field]:
            setattr(user, field, DEV_PROFILE[field])
            user_changed.append(field)

    profile = user.profile
    profile_changed = []
    for field in ("phone_number", "city"):
        if getattr(profile, field) != DEV_PROFILE[field]:
            setattr(profile, field, DEV_PROFILE[field])
            profile_changed.append(field)

    if user_changed:
        user.save(update_fields=user_changed)
    if profile_changed:
        profile.save(update_fields=profile_changed)


def get_dev_user():
    """Mengambil user dev untuk API cart. Hanya tersedia saat DEBUG=True."""
    if not settings.DEBUG:
        return None
    username = getattr(settings, "CART_DEV_AUTO_USERNAME", "") or DEV_BUYER_DEFAULT_USERNAME
    user, _ = get_user_model().objects.get_or_create(
        username=username,
        defaults={"first_name": DEV_PROFILE["first_name"], "last_name": DEV_PROFILE["last_name"]},
    )
    if getattr(user.profile, "is_seller", False):
        return None
    _sync_dev_profile(user)
    return user

class DevAutoAuthentication(BaseAuthentication):
    """DEV ONLY: memakai user dev untuk request cart tanpa token.

    Aktif hanya jika DEBUG=True. Request yang membawa header Authorization
    tetap diproses oleh TokenAuthentication seperti biasa.
    """

    def authenticate(self, request):
        if not settings.DEBUG:
            return None
        if request.META.get("HTTP_AUTHORIZATION"):
            return None
        user = get_dev_user()
        if user is None:
            return None
        return (user, None)

    def authenticate_header(self, request):
        # Dipakai DRF untuk memilih status 401 saat tidak ada user.
        return "Token"
