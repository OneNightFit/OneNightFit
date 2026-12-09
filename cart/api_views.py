"""REST API Cart untuk aplikasi mobile (Flutter) dan klien lain.

Semua endpoint hanya bisa diakses buyer. Logika keranjang tetap berada di
services.py, sedangkan penyimpanan ke database dilakukan lewat storage.py.
"""
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Product
from . import services, storage, catalog
from .api_permissions import IsBuyer
from .models import Cart, Rental
from .reports import get_seller_report
from .serializers import (
    AddItemSerializer,
    CheckoutSerializer,
    SelectStoreSerializer,
    UpdateItemSerializer,
)

def _recommendations(state):
    """Produk acak dari Catalog yang tersedia dan belum ada di cart."""
    cart_ids = [item["id"] for item in state["items"]]
    return [
        {
            "id": str(p["id"]),
            "name": p["name"],
            "image": p["image"],
            "size": p["size"],
            "store_name": p["store_name"],
            "price": p["price"],
            "price_display": services.format_rupiah(p["price"]) + "/Day",
            "rating": p["rating"],
        }
        for p in catalog.recommended_products(exclude_ids=cart_ids, limit=8)
    ]

def _apply(request, change):
    """Memuat keranjang, menjalankan perubahan, menyimpan, lalu mengembalikan ringkasan."""
    state = storage.load_state(request.user)
    try:
        change(state)
    except services.CartError as exc:
        return Response({"ok": False, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    storage.save_state(request.user, state)
    return Response({
        "ok": True,
        "cart": {**services.build_cart(state), "recommendations": _recommendations(state)},
    })

class CartAPIView(APIView):
    """Dasar untuk semua view cart: autentikasi dan permission yang sama."""

    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated, IsBuyer]

class CartView(CartAPIView):
    """GET: ringkasan keranjang milik user yang sedang login."""

    def get(self, request):
        state = storage.load_state(request.user)
        return Response({
            "ok": True,
            "cart": {**services.build_cart(state), "recommendations": _recommendations(state)},
        })

class CartItemListView(CartAPIView):
    """POST: menambahkan produk dari catalog ke keranjang."""

    def post(self, request):
        serializer = AddItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _apply(
            request,
            lambda state: services.add_item(
                state, data["product_id"], data["days"], size=data.get("size")
            ),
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

                # Jika ada item terpilih yang sedang disewa orang lain, tolak dengan 409
                selected_ids = [item["id"] for item in state["items"] if item["selected"]]
                if selected_ids and catalog.unorderable_product_ids(selected_ids):
                    return Response(
                        {"ok": False, "errors": ["A product in this cart was just rented by someone else. Please review your cart."]},
                        status=status.HTTP_409_CONFLICT,
                    )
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



def _is_seller(user):
    return bool(getattr(getattr(user, "profile", None), "is_seller", False))


def _rental_store_name(rental):
    """Ambil nama toko terbaru, bukan snapshot nama saat checkout lama."""
    seller = getattr(rental, "seller", None)
    shop_name = (getattr(getattr(seller, "profile", None), "shop_name", "") or "").strip()
    if shop_name:
        return shop_name
    if seller is not None:
        return seller.get_full_name().strip() or seller.get_username()

    product = Product.objects.filter(pk=rental.product_uuid).select_related("seller__profile").first()
    product_seller = getattr(product, "seller", None)
    shop_name = (getattr(getattr(product_seller, "profile", None), "shop_name", "") or "").strip()
    if shop_name:
        return shop_name
    if product_seller is not None:
        return product_seller.get_full_name().strip() or product_seller.get_username()
    return rental.store_name


def _rental_payload(rental):
    return {
        "id": rental.pk,
        "status": rental.status,
        "product_name": rental.product_name,
        "store_name": _rental_store_name(rental),
        "days": rental.days,
        "total": rental.total,
        "total_display": services.format_rupiah(rental.total),
        "rental_date": str(rental.rental_date),
    }


class RentalApproveView(APIView):
    """POST: seller menyetujui rental berstatus pending untuk produk miliknya."""

    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, rental_id):
        if not _is_seller(request.user):
            return Response({"ok": False, "error": "Only sellers can approve rentals."}, status=status.HTTP_403_FORBIDDEN)
        rental = get_object_or_404(Rental, pk=rental_id)
        # Rental lama mungkin belum memiliki seller_id. Dalam kasus tersebut,
        # kepemilikan produk menjadi sumber kebenaran untuk seller yang boleh approve.
        if rental.seller_id != request.user.pk:
            owns_product = Product.objects.filter(
                pk=rental.product_uuid,
                seller=request.user,
            ).exists()
            if not owns_product:
                raise Http404
            rental.seller_id = request.user.pk
        if rental.status != Rental.STATUS_PENDING:
            return Response({"ok": False, "error": "Only pending rentals can be approved."}, status=status.HTTP_400_BAD_REQUEST)
        rental.status = Rental.STATUS_APPROVED
        rental.save(update_fields=["status", "seller"])
        return Response({"ok": True, "rental": _rental_payload(rental)})


class RentalReturnView(APIView):
    """POST: buyer atau seller dari rental tersebut menandai rental approved sebagai dikembalikan."""

    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, rental_id):
        rental = get_object_or_404(Rental, pk=rental_id)
        if request.user.pk not in (rental.buyer_id, rental.seller_id):
            return Response({"ok": False, "error": "You are not part of this rental."}, status=status.HTTP_403_FORBIDDEN)
        if rental.status != Rental.STATUS_APPROVED:
            return Response({"ok": False, "error": "Only approved rentals can be returned."}, status=status.HTTP_400_BAD_REQUEST)
        rental.status = Rental.STATUS_RETURNED
        rental.save(update_fields=["status"])
        return Response({"ok": True, "rental": _rental_payload(rental)})



def _rental_list_payload(rental, for_seller):
    item = {
        "id": rental.pk,
        "status": rental.status,
        "product_name": rental.product_name,
        "image": rental.image,
        "store_name": _rental_store_name(rental),
        "days": rental.days,
        "total": rental.total,
        "total_display": services.format_rupiah(rental.total),
        "rental_date": str(rental.rental_date),
    }
    if for_seller:
        buyer = rental.buyer
        item["renter_name"] = buyer.get_full_name().strip() or buyer.username
    return item


def _report_payload(report):
    return {
        "products_listed": report.products_listed,
        "active_rentals": report.active_rentals,
        "total_rentals": report.total_rentals,
        "total_earnings": report.total_earnings,
        "total_earnings_display": report.total_earnings_display,
        "monthly_bars": [
            {"label": b.label, "amount": b.amount, "amount_display": b.amount_display, "percent": b.percent}
            for b in report.monthly_bars
        ],
        "top_items": [{"name": t.name, "rentals": t.rentals} for t in report.top_items],
        "recent_rentals": [
            {
                "id": r.id,
                "item": r.item,
                "renter": r.renter,
                "date": str(r.date),
                "status": r.status,
                "amount": r.amount,
                "amount_display": r.amount_display,
            }
            for r in report.recent_rentals
        ],
    }


class RentalListView(APIView):
    """GET: riwayat rental sesuai role. Buyer melihat pesanannya, seller melihat rental produknya."""

    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        for_seller = _is_seller(request.user)
        if for_seller:
            queryset = Rental.objects.filter(seller=request.user)
        else:
            queryset = Rental.objects.filter(buyer=request.user)
        rentals = queryset.select_related("buyer").order_by("-created_at", "-id")
        return Response({
            "ok": True,
            "role": "seller" if for_seller else "buyer",
            "rentals": [_rental_list_payload(r, for_seller) for r in rentals],
        })


class SellerReportView(APIView):
    """GET: ringkasan toko untuk seller: earnings, jumlah rental, grafik bulanan, dan item terlaris."""

    authentication_classes = [TokenAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not _is_seller(request.user):
            return Response({"ok": False, "error": "Only sellers can view the shop report."}, status=status.HTTP_403_FORBIDDEN)
        report = get_seller_report(request.user)
        return Response({"ok": True, "report": _report_payload(report)})
