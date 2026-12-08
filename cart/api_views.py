from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import services, storage


class CartAddSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    days = serializers.IntegerField(required=False, default=1, min_value=1, max_value=30)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def cart_add(request):
    """Add an available catalog product to the signed-in buyer's cart."""
    if getattr(getattr(request.user, "profile", None), "is_seller", False):
        return Response(
            {"detail": "Cart is not available to sellers."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = CartAddSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    state = storage.load_state(request.user)
    try:
        services.add_item(
            state,
            serializer.validated_data["product_id"],
            serializer.validated_data["days"],
            False,
        )
    except services.CartError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    storage.save_state(request.user, state)
    return Response({"ok": True, "cart": services.build_cart(state)})
"""REST API Cart untuk aplikasi mobile (Flutter) dan klien lain.

Semua endpoint hanya bisa diakses buyer. Logika keranjang tetap berada di
services.py, sedangkan penyimpanan ke database dilakukan lewat storage.py.
"""
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services, storage
from .api_auth import DevAutoAuthentication
from .api_permissions import IsBuyer
from .models import Cart, Rental
from .serializers import (
    AddItemSerializer,
    CheckoutSerializer,
    SelectStoreSerializer,
    UpdateItemSerializer,
)

def _apply(request, change):
    """Memuat keranjang, menjalankan perubahan, menyimpan, lalu mengembalikan ringkasan."""
    state = storage.load_state(request.user)
    try:
        change(state)
    except services.CartError as exc:
        return Response({"ok": False, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    storage.save_state(request.user, state)
    return Response({"ok": True, "cart": services.build_cart(state)})

class CartAPIView(APIView):
    """Dasar untuk semua view cart: autentikasi dan permission yang sama."""

    authentication_classes = [DevAutoAuthentication, TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated, IsBuyer]

class CartView(CartAPIView):
    """GET: ringkasan keranjang milik user yang sedang login."""

    def get(self, request):
        state = storage.load_state(request.user)
        return Response({"ok": True, "cart": services.build_cart(state)})

class CartItemListView(CartAPIView):
    """POST: menambahkan produk dari catalog ke keranjang."""

    def post(self, request):
        serializer = AddItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _apply(
            request,
            lambda state: services.add_item(state, data["product_id"], data["days"]),
        )

class CartItemDetailView(CartAPIView):
    """PATCH: mengubah durasi dan/atau pilihan produk.
    DELETE: menghapus produk dari keranjang."""

    def patch(self, request, product_id):
        serializer = UpdateItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        def change(state):
            if "days" in data:
                services.set_days(state, product_id, data["days"])
            if "selected" in data:
                services.set_selected(state, product_id, "true" if data["selected"] else "false")

        return _apply(request, change)

    def delete(self, request, product_id):
        return _apply(request, lambda state: services.remove_item(state, product_id))

class CartSelectStoreView(CartAPIView):
    """POST: memilih atau membatalkan seluruh produk dari satu toko."""

    def post(self, request):
        serializer = SelectStoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _apply(
            request,
            lambda state: services.set_store_selected(
                state, data["store"], "true" if data["selected"] else "false"
            ),
        )


def _profile_errors(user):
    """Profil wajib lengkap (nama, telepon, kota) sebelum checkout, sama seperti web."""
    name = user.get_full_name().strip()
    phone = user.profile.phone_number.strip()
    city = user.profile.city.strip()
    if name and phone and city:
        return []
    return ["Please complete your profile with your name, phone number, and city before checkout."]

class CartCheckoutView(CartAPIView):
    """GET: data untuk layar checkout.
    POST: memproses checkout. Item yang dibeli dihapus dari keranjang dan dicatat sebagai Rental pending.
    """

    def get(self, request):
        state = storage.load_state(request.user)
        summary = services.checkout_summary(state)
        profile_errors = _profile_errors(request.user)
        return Response({
            "ok": True,
            "checkout": {
                "stores": summary["stores"],
                "total": summary["total"],
                "total_display": summary["total_display"],
                "selected_count": summary["selected_count"],
                "is_empty": summary["is_empty"],
                "user_info": {
                    "name": request.user.get_full_name().strip(),
                    "phone": request.user.profile.phone_number.strip(),
                    "address": request.user.profile.city.strip(),
                },
                "profile_complete": not profile_errors,
                "shipping_options": list(services.SHIPPING_OPTIONS),
                "payment_methods": list(services.PAYMENT_METHODS),
            },
        })

    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user

        try:
            with transaction.atomic():
                # Kunci baris cart agar dua checkout bersamaan dari user yang sama tidak berjalan bersamaan.
                cart, _ = Cart.objects.get_or_create(user=user)
                Cart.objects.select_for_update().get(pk=cart.pk)

                state = storage.load_state(user)
                summary = services.checkout_summary(state)

                errors = _profile_errors(user) or services.validate_checkout(
                    summary, data["shipping"], data["payment"]
                )
                if errors:
                    return Response({"ok": False, "errors": errors}, status=status.HTTP_400_BAD_REQUEST)

                product_ids = [item["id"] for store in summary["stores"] for item in store["items"]]
                if Rental.objects.filter(
                    product_uuid__in=product_ids,
                    status__in=(Rental.STATUS_PENDING, Rental.STATUS_APPROVED),
                ).exists():
                    raise services.CartError("A product in this cart was just rented by someone else.")

                services.complete_checkout(state, summary)
                storage.save_state(user, state)
                storage.record_rentals(user, summary)
        except (services.CartError, IntegrityError):
            return Response(
                {"ok": False, "errors": ["A product in this cart was just rented by someone else. Please review your cart."]},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "ok": True,
                "message": "Your rental is confirmed!",
                "total": summary["total"],
                "total_display": summary["total_display"],
                "rentals": [
                    {
                        "product_id": str(item["id"]),
                        "name": item["name"],
                        "store_slug": store["slug"],
                        "store_name": store["name"],
                        "days": item["days"],
                        "total": item["subtotal"],
                        "status": Rental.STATUS_PENDING,
                    }
                    for store in summary["stores"]
                    for item in store["items"]
                ],
            },
            status=status.HTTP_201_CREATED,
        )