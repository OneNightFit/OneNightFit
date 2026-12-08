from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication


class DevAutoAuthentication(BaseAuthentication):
    """DEV ONLY: memakai user tetap untuk request tanpa token.

    Aktif hanya jika DEBUG=True dan CART_DEV_AUTO_USERNAME diisi.
    Request yang membawa header Authorization tetap diproses oleh
    TokenAuthentication seperti biasa.
    """

    def authenticate(self, request):
        if not settings.DEBUG:
            return None
        username = getattr(settings, "CART_DEV_AUTO_USERNAME", "")
        if not username:
            return None
        if request.META.get("HTTP_AUTHORIZATION"):
            return None
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            return None
        return (user, None)